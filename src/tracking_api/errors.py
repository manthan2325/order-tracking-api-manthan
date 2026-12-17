import logging
from collections.abc import Mapping

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

logger = logging.getLogger(__name__)


class OrderNotFound(Exception):

    def __init__(self, order_id: str) -> None:
        super().__init__(f"Order {order_id} not found")


class InvalidOrderState(Exception):
    pass


def error_response(
    request: Request,
    status_code: int,
    code: str,
    message: str,
    *,
    details: list[dict[str, str]] | None = None,
    headers: Mapping[str, str] | None = None,
) -> JSONResponse:
    request_id = request.state.request_id
    error: dict[str, object] = {
        "code": code,
        "message": message,
        "request_id": request_id,
    }

    if details is not None:
        error["details"] = details

    response = JSONResponse(
        status_code=status_code,
        content={"error": error},
        headers=headers,
    )
    response.headers["X-Request-ID"] = request_id
    return response


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(OrderNotFound)
    async def handle_order_not_found(
        request: Request, exc: OrderNotFound
    ) -> JSONResponse:
        return error_response(request, 404, "ORDER_NOT_FOUND", str(exc))

    @app.exception_handler(InvalidOrderState)
    async def handle_invalid_order_state(
        request: Request, exc: InvalidOrderState
    ) -> JSONResponse:
        return error_response(request, 409, "INVALID_ORDER_STATE", str(exc))

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        details = []
        for error in exc.errors():
            location = error["loc"]
            source, *parts = location
            field = ".".join(str(part) for part in parts) or str(source)
            details.append({"field": field, "issue": error["msg"]})

        return error_response(
            request,
            422,
            "VALIDATION_ERROR",
            "Request validation failed",
            details=details,
        )

    @app.exception_handler(StarletteHTTPException)
    async def handle_http_error(
        request: Request, exc: StarletteHTTPException
    ) -> JSONResponse:
        if exc.status_code == 500:
            return await handle_unexpected_error(request, exc)

        message = exc.detail if isinstance(exc.detail, str) else "Request failed"
        code = "UNAUTHORIZED" if exc.status_code == 401 else f"HTTP_{exc.status_code}"
        return error_response(
            request, exc.status_code, code, message, headers=exc.headers
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_error(request: Request, exc: Exception) -> JSONResponse:
        return unexpected_error_response(request, exc)


def unexpected_error_response(request: Request, exc: Exception) -> JSONResponse:
    logger.error(
        "Unexpected error request_id=%s",
        request.state.request_id,
        exc_info=exc,
    )
    return error_response(request, 500, "INTERNAL", "Internal server error")
