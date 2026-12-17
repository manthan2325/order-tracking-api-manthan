from fastapi import (
    FastAPI,
    status,
    Response,
    Request,
    Query,
    HTTPException,
    APIRouter,
    Depends,
)
from typing import Annotated
from .models import OrderCreate, OrderResponse, OrderStatus
from .repository import OrderRecord, OrderRepository

from .deps import get_repository, require_api_key

from .errors import InvalidOrderState, OrderNotFound, install_error_handlers
from .middleware import install_request_id_middleware


import asyncio
from contextlib import asynccontextmanager

import httpx

from .config import get_settings
from .couriers import CourierGateway
from .deps import get_courier_gateway


from .webhooks import router as webhook_router

VERSION = "0.1.0"


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()

    async with httpx.AsyncClient(timeout=settings.courier_timeout_seconds) as client:
        app.state.courier_gateway = CourierGateway(
            client=client,
            base_urls={
                "swiftkart": settings.swiftkart_base_url,
                "bluepost": settings.bluepost_base_url,
                "dashline": settings.dashline_base_url,
            },
            timeout=settings.courier_timeout_seconds,
            limiter=asyncio.Semaphore(3),
        )
        yield


app = FastAPI(
    title="Unified Order Tracking API",
    version=VERSION,
    lifespan=lifespan,
)

install_request_id_middleware(app)
install_error_handlers(app)


v1_router = APIRouter(prefix="/v1", dependencies=[Depends(require_api_key)])

RepositoryDep = Annotated[OrderRepository, Depends(get_repository)]


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "version": VERSION}


@app.get("/ready")
def ready(request: Request) -> dict[str, str]:
    gateway = getattr(request.app.state, "courier_gateway", None)
    if gateway is None or gateway.client.is_closed:
        raise HTTPException(status_code=503, detail="Tracking gateway is unavailable")
    return {"status": "ready"}


def get_order_or_404(order_id: str, repository: OrderRepository) -> OrderRecord:
    order = repository.get(order_id)
    if order is None:
        raise OrderNotFound(order_id)
    return order


@v1_router.post(
    "/orders", response_model=OrderResponse, status_code=status.HTTP_201_CREATED
)
def create_order(
    request: OrderCreate, response: Response, repository: RepositoryDep
) -> OrderRecord:
    order = repository.create(request)
    response.headers["Location"] = f"/v1/orders/{order.order_id}"
    return order


@v1_router.get("/orders", response_model=list[OrderResponse])
def list_orders(
    response: Response,
    repository: RepositoryDep,
    status: OrderStatus | None = None,
    limit: Annotated[int, Query(ge=1)] = 10,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[OrderRecord]:
    orders, total_count = repository.list_orders(status, limit, offset)
    response.headers["X-Total-Count"] = str(total_count)
    return orders


@v1_router.get("/orders/{order_id}", response_model=OrderResponse)
def get_order(order_id: str, repository: RepositoryDep) -> OrderRecord:
    return get_order_or_404(order_id, repository)


@v1_router.delete(
    "/orders/{order_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
)
def cancel_order(order_id: str, repository: RepositoryDep) -> Response:
    order = get_order_or_404(order_id, repository)

    if order.status in ("PICKED_UP", "IN_TRANSIT", "OUT_FOR_DELIVERY", "DELIVERED"):
        raise InvalidOrderState("Cannot cancel the order with a shipment in transit")

    repository.remove(order_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


GatewayDep = Annotated[CourierGateway, Depends(get_courier_gateway)]


@v1_router.get("/orders/{order_id}/tracking")
async def track_order(
    order_id: str,
    response: Response,
    repository: RepositoryDep,
    gateway: GatewayDep,
) -> dict[str, object]:
    get_order_or_404(order_id, repository)

    results, errors = await gateway.fetch_all(order_id)
    partial = bool(errors)

    if partial:
        response.headers["X-Partial-Result"] = "true"

    return {
        "order_id": order_id,
        "results": results,
        "errors": errors,
        "partial": partial,
    }


app.include_router(v1_router)
app.include_router(webhook_router)
