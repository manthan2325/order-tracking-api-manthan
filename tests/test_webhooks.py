import hashlib
import hmac
import json

import pytest
from fastapi.testclient import TestClient

from tracking_api import main
from tracking_api.config import Settings, get_settings
from tracking_api.deps import get_repository
from tracking_api.models import OrderCreate
from tracking_api.repository import OrderRepository


@pytest.fixture
def webhook_client(monkeypatch):
    settings = Settings(
        _env_file=None, api_keys=["test-key"], webhook_secret="test-secret"
    )
    repo = OrderRepository()
    order = repo.create(
        OrderCreate.model_validate(
            {
                "customer_name": "Asha",
                "phone": "9876543210",
                "address": {
                    "line1": "12 Anna Salai",
                    "city": "Chennai",
                    "pincode": "600002",
                },
                "items": [{"sku": "SKU-1", "qty": 2, "unit_price": "249.50"}],
                "payment_mode": "PREPAID",
            }
        )
    )
    repo.register_shipment(order.order_id, "FS123")
    monkeypatch.setattr(main, "get_settings", lambda: settings)
    monkeypatch.setitem(main.app.dependency_overrides, get_settings, lambda: settings)
    monkeypatch.setitem(main.app.dependency_overrides, get_repository, lambda: repo)
    with TestClient(main.app) as client:
        yield client, order


def send(client, *, signature=True, **changes):
    event = {
        "event_id": "evt-501",
        "awb": "FS123",
        "status": "DELIVERED",
        "occurred_at": "2026-11-23T14:20:00Z",
    }
    event.update(changes)
    body = json.dumps(event).encode()
    digest = hmac.new(b"test-secret", body, hashlib.sha256).hexdigest()
    headers = (
        {}
        if signature is None
        else {
            "X-Signature": f"sha256={digest}" if signature else "sha256=invalid",
        }
    )
    return client.post("/v1/webhooks/courier", content=body, headers=headers)


def test_signed_event_updates_the_order_and_duplicates_are_ignored(webhook_client):
    client, order = webhook_client
    first = send(client)
    assert first.status_code == 202
    assert first.json() == {"accepted": True}
    assert order.status == "DELIVERED"
    duplicate = send(client, status="IN_TRANSIT")
    assert duplicate.status_code == 202
    assert duplicate.json() == {"accepted": True, "duplicate": True}
    assert order.status == "DELIVERED"


@pytest.mark.parametrize("signature", [None, False])
def test_missing_or_wrong_signature_returns_401(webhook_client, signature):
    client, order = webhook_client
    response = send(client, signature=signature, status="UNKNOWN")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHORIZED"
    assert order.status == "CREATED"


def test_invalid_status_returns_422(webhook_client):
    client, order = webhook_client
    response = send(client, status="UNKNOWN")
    assert response.status_code == 422
    assert response.json()["error"]["details"][0]["field"] == "status"
    assert order.status == "CREATED"


def test_unknown_awb_returns_404(webhook_client):
    client, _ = webhook_client
    assert send(client, awb="UNKNOWN").status_code == 404


def test_older_event_cannot_overwrite_newer_state(webhook_client):
    client, order = webhook_client
    assert send(client).status_code == 202
    assert (
        send(
            client,
            event_id="evt-older",
            status="IN_TRANSIT",
            occurred_at="2026-11-23T13:00:00Z",
        ).status_code
        == 202
    )
    assert order.status == "DELIVERED"
