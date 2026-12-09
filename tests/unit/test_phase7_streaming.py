from __future__ import annotations

import uuid

import httpx
import pytest

from app.main import app
from app.services.streaming.stream_manager import (
    generate_simulated_burst,
    is_anomalous_event,
    normalize_outgoing_event,
)


def test_anomaly_detection_and_simulated_tagging() -> None:
    normal_evt = {"event_type": "order", "amount": 250.0, "velocity_1h": 1, "is_simulated": False}
    high_amount_evt = {"event_type": "order", "amount": 15000.0, "velocity_1h": 1}
    high_velocity_evt = {"event_type": "payment", "amount": 80.0, "velocity_1h": 12}

    assert is_anomalous_event(normal_evt) is False
    assert is_anomalous_event(high_amount_evt) is True
    assert is_anomalous_event(high_velocity_evt) is True

    company_id = uuid.uuid4()
    burst = generate_simulated_burst(company_id, count=5)
    assert len(burst) == 5
    assert all(evt["is_simulated"] is True for evt in burst)
    assert any(is_anomalous_event(evt) for evt in burst)

    formatted = normalize_outgoing_event(str(company_id), burst[-1])
    assert formatted["status"] == "flagged"
    assert formatted["isSimulated"] is True


@pytest.mark.asyncio
async def test_realtime_endpoints_require_authentication() -> None:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        status_res = await client.get("/api/v1/realtime/status")
        assert status_res.status_code == 401

        alerts_res = await client.get("/api/v1/realtime/alerts")
        assert alerts_res.status_code == 401

        ingest_res = await client.post("/api/v1/ingest/events", json={"events": [{"amount": 100}]})
        assert ingest_res.status_code == 401
