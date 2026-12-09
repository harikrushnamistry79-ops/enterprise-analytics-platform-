from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import AuthenticatedContext, get_tenant_db, require_permissions
from app.core.mongodb import get_mongo_db
from app.schemas.assistant import (
    AssistantQueryRequest,
    AssistantQueryResponse,
    AssistantSessionItem,
)
from app.schemas.common import APIResponse, ok
from app.services.ai_assistant.assistant_service import answer_bi_question
from app.services.audit import record_audit_log

router = APIRouter(prefix="/assistant", tags=["AI BI Assistant"])


@router.post("/query", response_model=APIResponse[AssistantQueryResponse])
async def ask_ai_assistant(
    request: Request,
    payload: AssistantQueryRequest,
    ctx: AuthenticatedContext = Depends(require_permissions("assistant:query")),
    db: AsyncSession = Depends(get_tenant_db),
) -> APIResponse[AssistantQueryResponse]:
    response = await answer_bi_question(
        db=db,
        company_id=ctx.company.id,
        user_id=ctx.user.id,
        question=payload.question,
        dataset_id=payload.dataset_id,
        session_id=payload.session_id,
    )
    await record_audit_log(
        db,
        action="assistant.query",
        resource_type="datasets",
        company_id=ctx.company.id,
        user_id=ctx.user.id,
        resource_id=str(payload.dataset_id) if payload.dataset_id else None,
        details={"provider": response.provider_used, "has_sql": bool(response.generated_sql)},
        request=request,
    )
    return ok(response)


@router.get("/history", response_model=APIResponse[list[AssistantSessionItem]])
async def get_chat_history(
    ctx: AuthenticatedContext = Depends(require_permissions("assistant:query")),
) -> APIResponse[list[AssistantSessionItem]]:
    sessions: list[AssistantSessionItem] = []
    try:
        mongo = get_mongo_db()
        cursor = (
            mongo["ai_chat_sessions"]
            .find({"company_id": str(ctx.company.id), "user_id": str(ctx.user.id)})
            .sort("updated_at", -1)
            .limit(10)
        )
        async for doc in cursor:
            sessions.append(
                AssistantSessionItem(
                    session_id=str(doc.get("session_id")),
                    updated_at=str(doc.get("updated_at", "")),
                    messages=doc.get("messages", []),
                )
            )
    except RuntimeError:
        pass
    return ok(sessions)


@router.delete("/history/{session_id}", response_model=APIResponse[dict[str, str]])
async def delete_chat_session(
    session_id: str,
    ctx: AuthenticatedContext = Depends(require_permissions("assistant:query")),
) -> APIResponse[dict[str, str]]:
    try:
        mongo = get_mongo_db()
        await mongo["ai_chat_sessions"].delete_one(
            {
                "company_id": str(ctx.company.id),
                "user_id": str(ctx.user.id),
                "session_id": session_id,
            }
        )
    except RuntimeError:
        pass
    return ok({"message": "Conversation history deleted."})
