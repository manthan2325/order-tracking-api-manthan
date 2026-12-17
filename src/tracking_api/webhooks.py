import hashlib
import hmac
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, Header, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from pydantic import ValidationError

from .config import Settings, get_settings
from .deps import get_repository
from .models import WebhookEvent
from .repository import OrderRepository

router = APIRouter(prefix="/v1/webhooks", tags=["webhooks"])


@router.post("/courier", status_code=202)
async def courier_webhook(
    request: Request,
    background_tasks: BackgroundTasks,
    repository: Annotated[OrderRepository, Depends(get_repository)],
    settings: Annotated[Settings, Depends(get_settings)],
    signature: Annotated[str | None, Header(alias="X-Signature")] = None,
) -> dict[str, bool]:
    body = await request.body()
    digest = hmac.new(
        settings.webhook_secret.get_secret_value().encode(), body, hashlib.sha256
    ).hexdigest()
    expected = f"sha256={digest}".encode()
    if signature is None or not hmac.compare_digest(signature.encode(), expected):
        raise HTTPException(401, "Missing or invalid webhook signature")

    try:
        event = WebhookEvent.model_validate_json(body)
    except ValidationError as exc:
        raise RequestValidationError(
            [{**error, "loc": ("body", *error["loc"])} for error in exc.errors()]
        ) from exc

    try:
        queued = repository.queue_webhook(event)
    except KeyError as exc:
        raise HTTPException(404, "Shipment AWB not found") from exc
    if not queued:
        return {"accepted": True, "duplicate": True}

    background_tasks.add_task(repository.apply_webhook, event)
    return {"accepted": True}
