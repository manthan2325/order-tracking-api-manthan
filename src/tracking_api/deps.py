from hmac import compare_digest
from .config import Settings, get_settings
from fastapi import Depends, Header, HTTPException, Request, status
from .repository import OrderRepository
from typing import Annotated

from .couriers import CourierGateway

_repository = OrderRepository()


def get_repository() -> OrderRepository:
    return _repository


def require_api_key(
    settings: Annotated[Settings, Depends(get_settings)],
    api_key: Annotated[str | None, Header(alias="X-API-KEY")] = None,
) -> None:
    if not api_key or not any(
        key and compare_digest(api_key.encode("utf-8"), key.encode("utf-8"))
        for key in settings.api_keys
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or invalid API key",
        )


def get_courier_gateway(request: Request) -> CourierGateway:
    return request.app.state.courier_gateway
