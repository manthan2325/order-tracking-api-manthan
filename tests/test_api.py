import asyncio
import logging

import httpx
import pytest
import respx
from fastapi.testclient import TestClient

from tracking_api import main
from tracking_api.config import Settings, get_settings
from tracking_api.couriers import CourierGateway
from tracking_api.deps import get_repository, require_api_key
from tracking_api.repository import OrderRepository


def payload():
    return {
        "customer_name": "Asha",
        "phone": "9876543210",
        "address": {"line1": "12 Anna Salai", "city": "Chennai", "pincode": "600002"},
        "items": [{"sku": "SKU-1", "qty": 2, "unit_price": "249.50"}],
        "payment_mode": "PREPAID",
    }


@pytest.fixture
def api(monkeypatch):
    settings = Settings(
        _env_file=None,
        api_keys=["test-key"],
        webhook_secret="test-secret",
        swiftkart_base_url="https://swiftkart.test",
        bluepost_base_url="https://bluepost.test",
        dashline_base_url="https://dashline.test",
    )
    repo = OrderRepository()
    monkeypatch.setattr(main, "get_settings", lambda: settings)
    monkeypatch.setitem(main.app.dependency_overrides, get_settings, lambda: settings)
    monkeypatch.setitem(main.app.dependency_overrides, get_repository, lambda: repo)
    with TestClient(main.app) as client:
        yield client, repo


HEADERS = {"X-API-Key": "test-key"}


@pytest.mark.parametrize(
    "route,key,value",
    [
        ("/health", "status", "ok"),
        ("/ready", "status", "ready"),
    ],
)
def test_public_checks(api, route, key, value):
    client, _ = api
    response = client.get(route)
    assert response.status_code == 200
    assert response.json()[key] == value


@pytest.mark.parametrize("headers", [{}, {"X-API-Key": "wrong"}])
def test_api_key_rejection(api, headers):
    client, _ = api
    response = client.get("/v1/orders", headers=headers)
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHORIZED"


def test_override_api_key(api, monkeypatch):
    client, _ = api
    monkeypatch.setitem(main.app.dependency_overrides, require_api_key, lambda: None)
    assert client.get("/v1/orders").status_code == 200


def test_create_fetch_list_and_cancel(api):
    client, _ = api
    created = client.post("/v1/orders", json=payload(), headers=HEADERS)
    assert created.status_code == 201
    assert created.json() == {
        "order_id": "ORD-1001",
        "status": "CREATED",
        "total": "499.00",
    }
    url = created.headers["Location"]
    assert client.get(url, headers=HEADERS).json() == created.json()
    page = client.get("/v1/orders?status=CREATED&limit=1&offset=1", headers=HEADERS)
    assert page.headers["X-Total-Count"] == "1"
    assert page.json() == []
    deleted = client.delete(url, headers=HEADERS)
    assert deleted.status_code == 204
    assert not deleted.content
    assert client.get(url, headers=HEADERS).status_code == 404


@pytest.mark.parametrize(
    "method,path",
    [
        ("GET", "/v1/orders/unknown"),
        ("DELETE", "/v1/orders/unknown"),
        ("GET", "/v1/orders/unknown/tracking"),
    ],
)
def test_missing_orders(api, method, path):
    client, _ = api
    response = client.request(method, path, headers=HEADERS)
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "ORDER_NOT_FOUND"


def test_cannot_cancel_in_transit(api):
    client, repo = api
    created = client.post("/v1/orders", json=payload(), headers=HEADERS)
    order = repo.get(created.json()["order_id"])
    order.status = "IN_TRANSIT"
    response = client.delete(created.headers["Location"], headers=HEADERS)
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "INVALID_ORDER_STATE"


@pytest.mark.parametrize("query", ["limit=0", "offset=-1", "status=UNKNOWN"])
def test_invalid_list_filters(api, query):
    client, _ = api
    assert client.get(f"/v1/orders?{query}", headers=HEADERS).status_code == 422


@pytest.mark.parametrize(
    "field,value",
    [
        ("customer_name", "A"),
        ("customer_name", "A" * 61),
        ("phone", "12345"),
        ("address.line1", "ab"),
        ("address.line1", "a" * 121),
        ("address.city", "A"),
        ("address.pincode", "012345"),
        ("items", []),
        ("items.0.sku", {}),
        ("items.0.qty", 0),
        ("items.0.qty", 21),
        ("items.0.unit_price", "0"),
        ("items.0.unit_price", "1.234"),
        ("payment_mode", "UNKNOWN"),
        ("payment_mode", "COD"),
        ("cod_amount", None),
    ],
)
def test_order_validation(api, field, value):
    client, _ = api
    data = payload()
    parts = field.split(".")
    parent = data
    for part in parts[:-1]:
        parent = parent[int(part)] if part.isdigit() else parent[part]
    parent[parts[-1]] = value
    response = client.post("/v1/orders", json=data, headers=HEADERS)
    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "VALIDATION_ERROR"
    assert error["request_id"] == response.headers["X-Request-ID"]


@pytest.mark.parametrize("amount,expected", [("499.00", 201), ("400.00", 422)])
def test_cod_amount(api, amount, expected):
    client, _ = api
    data = {**payload(), "payment_mode": "COD", "cod_amount": amount}
    assert client.post("/v1/orders", json=data, headers=HEADERS).status_code == expected


def test_request_id_in_log_and_response(api, caplog):
    client, _ = api
    with caplog.at_level(logging.INFO, logger="tracking_api.middleware"):
        response = client.get("/health", headers={"X-Request-ID": "demo-123"})
    assert response.headers["X-Request-ID"] == "demo-123"
    assert float(response.headers["X-Process-Time-ms"]) >= 0
    assert any(
        record.request_id == "demo-123" and "GET /health 200" in record.message
        for record in caplog.records
        if record.name == "tracking_api.middleware"
    )
    second = client.get("/health", headers={"X-Request-ID": "bad id"})
    assert second.headers["X-Request-ID"].startswith("req-")


def test_unexpected_error_is_safe_and_traced(api, monkeypatch, caplog):
    client, repo = api

    def broken(*args):
        raise RuntimeError("private error details")

    monkeypatch.setattr(repo, "list_orders", broken)
    response = client.get(
        "/v1/orders", headers={**HEADERS, "X-Request-ID": "failure-1"}
    )
    assert response.status_code == 500
    assert response.json()["error"] == {
        "code": "INTERNAL",
        "message": "Internal server error",
        "request_id": "failure-1",
    }
    assert "private error details" not in response.text
    assert "X-Process-Time-ms" in response.headers
    assert "Unexpected error request_id=failure-1" in caplog.text


@pytest.mark.parametrize("partial", [False, True])
def test_tracking_route_with_mocked_couriers(api, partial):
    client, _ = api
    url = client.post("/v1/orders", json=payload(), headers=HEADERS).headers["Location"]
    data = {"status": "IN_TRANSIT", "last_update": "2026-11-22T09:30:00Z"}
    with respx.mock(assert_all_called=True) as mock:
        for courier in ("swiftkart", "bluepost", "dashline"):
            route = mock.get(f"https://{courier}.test/tracking/ORD-1001")
            if partial and courier == "bluepost":
                route.mock(side_effect=httpx.ReadTimeout("demo"))
            else:
                route.respond(200, json=data)
        response = client.get(f"{url}/tracking", headers=HEADERS)
    assert response.status_code == 200
    assert response.json()["partial"] is partial
    assert len(response.json()["results"]) == (2 if partial else 3)
    assert response.headers.get("X-Partial-Result") == ("true" if partial else None)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "problem,reason",
    [
        ("http", "HTTP 503"),
        ("connection", "courier connection failed"),
        ("payload", "invalid tracking response"),
    ],
)
async def test_gateway_failure_mapping(problem, reason):
    with respx.mock(assert_all_called=True) as mock:
        route = mock.get("https://courier.test/tracking/ORD-1001")
        if problem == "http":
            route.respond(503)
        elif problem == "connection":
            route.mock(side_effect=httpx.ConnectError("demo"))
        else:
            route.respond(200, json={"status": "UNKNOWN"})
        async with httpx.AsyncClient() as client:
            gateway = CourierGateway(
                client, {"courier": "https://courier.test"}, 2, asyncio.Semaphore(1)
            )
            assert await gateway.fetch_all("ORD-1001") == (
                [],
                [{"courier": "courier", "reason": reason}],
            )
