from __future__ import annotations

import asyncio
import json
from uuid import UUID

import jwt
from fastapi import APIRouter, Depends, HTTPException, Query, Request, WebSocket, WebSocketDisconnect
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    AuthenticatedContext,
    get_tenant_db,
    is_token_revoked,
    require_permissions,
)
from app.core.config import settings
from app.core.database import bypass_rls_session
from app.core.redis_client import get_redis
from app.core.security import decode_token
from app.models import Company, Notification, User
from app.models.enums import CompanyStatus, NotificationCategory
from app.schemas.common import APIResponse, ok
from app.schemas.realtime import (
    AnomalyAlertSummary,
    RealtimeStatusResponse,
    SimulatorBurstRequest,
    StreamDispatchResponse,
)
from app.services.audit import record_audit_log
from app.services.streaming.stream_manager import (
    check_kafka_reachable,
    dispatch_stream_events,
    generate_simulated_burst,
)

router = APIRouter(prefix="/realtime", tags=["Real-Time Streaming"])
ws_router = APIRouter(tags=["Real-Time WebSocket"])


@router.get("/status", response_model=APIResponse[RealtimeStatusResponse])
async def get_realtime_status(
    ctx: AuthenticatedContext = Depends(require_permissions("stream:read")),
) -> APIResponse[RealtimeStatusResponse]:
    kafka_ok = await asyncio.to_thread(check_kafka_reachable)
    total_events = 0
    anomaly_count = 0
    total_amount = 0.0

    try:
        redis = get_redis()
        stats = await redis.hgetall(f"stream:kpi:company:{ctx.company.id}")
        total_events = int(stats.get("total_events") or 0)
        anomaly_count = int(stats.get("anomaly_count") or 0)
        total_amount = round(float(stats.get("total_amount") or 0.0), 2)
    except RuntimeError:
        pass

    return ok(
        RealtimeStatusResponse(
            kafka_connected=kafka_ok,
            topic=settings.KAFKA_EVENTS_TOPIC,
            total_events=total_events,
            anomaly_count=anomaly_count,
            total_amount=total_amount,
        )
    )


@router.get("/events", response_model=APIResponse[list[dict]])
async def get_recent_stream_events(
    limit: int = Query(default=25, ge=1, le=100),
    only_flagged: bool = Query(default=False),
    ctx: AuthenticatedContext = Depends(require_permissions("stream:read")),
) -> APIResponse[list[dict]]:
    events: list[dict] = []
    try:
        redis = get_redis()
        raw_list = await redis.lrange(f"stream:events:company:{ctx.company.id}", 0, limit - 1)
        for item in raw_list:
            parsed = json.loads(item)
            if only_flagged and parsed.get("status") != "flagged":
                continue
            events.append(parsed)
    except RuntimeError:
        pass
    return ok(events)


@router.get("/alerts", response_model=APIResponse[list[AnomalyAlertSummary]])
async def list_anomaly_alerts(
    limit: int = Query(default=25, ge=1, le=100),
    unread_only: bool = Query(default=False),
    ctx: AuthenticatedContext = Depends(require_permissions("stream:read")),
    db: AsyncSession = Depends(get_tenant_db),
) -> APIResponse[list[AnomalyAlertSummary]]:
    conditions = [
        Notification.company_id == ctx.company.id,
        Notification.category == NotificationCategory.ANOMALY,
    ]
    if unread_only:
        conditions.append(Notification.is_read.is_(False))

    rows = (
        await db.scalars(
            select(Notification)
            .where(*conditions)
            .order_by(Notification.created_at.desc())
            .limit(limit)
        )
    ).all()
    return ok(
        [
            AnomalyAlertSummary(
                id=n.id,
                severity=n.severity,
                title=n.title,
                message=n.message,
                is_read=n.is_read,
                is_simulated=n.is_simulated,
                created_at=n.created_at,
            )
            for n in rows
        ]
    )


@router.post("/alerts/{alert_id}/read", response_model=APIResponse[dict[str, str]])
async def mark_alert_read(
    alert_id: UUID,
    ctx: AuthenticatedContext = Depends(require_permissions("stream:read")),
    db: AsyncSession = Depends(get_tenant_db),
) -> APIResponse[dict[str, str]]:
    notif = await db.scalar(
        select(Notification).where(
            Notification.id == alert_id,
            Notification.company_id == ctx.company.id,
        )
    )
    if notif is None:
        raise HTTPException(status_code=404, detail="Alert not found.")
    notif.is_read = True
    return ok({"message": "Alert marked as read."})


@router.post("/simulator/burst", response_model=APIResponse[StreamDispatchResponse])
async def trigger_simulated_burst(
    request: Request,
    payload: SimulatorBurstRequest = SimulatorBurstRequest(),
    ctx: AuthenticatedContext = Depends(require_permissions("stream:manage")),
    db: AsyncSession = Depends(get_tenant_db),
) -> APIResponse[StreamDispatchResponse]:
    events = generate_simulated_burst(ctx.company.id, count=payload.count)
    result = await dispatch_stream_events(ctx.company.id, events, db)

    await record_audit_log(
        db,
        action="stream.simulator.burst",
        resource_type="notifications",
        company_id=ctx.company.id,
        user_id=ctx.user.id,
        details={
            "count": result.accepted_count,
            "flagged": result.flagged_count,
            "transport": result.transport,
            "is_simulated": True,
        },
        request=request,
    )
    return ok(
        StreamDispatchResponse(
            accepted_count=result.accepted_count,
            flagged_count=result.flagged_count,
            transport=result.transport,
            events=result.events,
        )
    )


@ws_router.websocket("/ws/v1/stream")
async def websocket_stream(websocket: WebSocket, token: str = Query(default="")) -> None:
    """Tenant-isolated real-time WebSocket stream backed by Redis Pub/Sub."""
    if not token:
        await websocket.close(code=4401)
        return

    try:
        payload = decode_token(token)
        if payload.get("type") != "access" or await is_token_revoked(payload.get("jti")):
            await websocket.close(code=4401)
            return
        user_id = UUID(str(payload["sub"]))
        token_company_id = UUID(str(payload["company_id"]))
    except (jwt.PyJWTError, KeyError, ValueError):
        await websocket.close(code=4401)
        return

    async with bypass_rls_session() as session:
        user = await session.scalar(select(User).where(User.id == user_id))
        if user is None or not user.is_active or user.company_id != token_company_id:
            await websocket.close(code=4403)
            return
        comp = await session.scalar(select(Company).where(Company.id == token_company_id))
        if comp is None or comp.status == CompanyStatus.SUSPENDED:
            await websocket.close(code=4403)
            return

    await websocket.accept()
    channel_name = f"ws:channel:company:{token_company_id}"
    await websocket.send_json({"type": "connected", "companyId": str(token_company_id)})

    try:
        redis = get_redis()
    except RuntimeError:
        await websocket.send_json({"type": "error", "message": "Redis Pub/Sub unavailable."})
        await websocket.close(code=1011)
        return

    pubsub = redis.pubsub()
    await pubsub.subscribe(channel_name)

    async def _forward_pubsub() -> None:
        async for message in pubsub.listen():
            if message["type"] == "message":
                await websocket.send_text(str(message["data"]))

    forward_task = asyncio.create_task(_forward_pubsub())
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        forward_task.cancel()
        try:
            await pubsub.unsubscribe(channel_name)
            await pubsub.aclose()
        except Exception:
            pass
