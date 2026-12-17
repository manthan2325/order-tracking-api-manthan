from fastapi import FastAPI ,status, Response,Query ,HTTPException, APIRouter,Depends
from typing import Annotated
from .models import OrderCreate, OrderResponse, OrderStatus
from .repository import OrderRecord ,OrderRepository

from .deps import get_repository, require_api_key





VERSION = "0.1.0"
app = FastAPI(
    title = "Unified Order Tracking API",
    version = VERSION
)


v1_router = APIRouter(
    prefix="/v1",
    dependencies=[Depends(require_api_key)]
)

RepositoryDep = Annotated[OrderRepository, Depends(get_repository)]

@app.get("/health")
def health()  -> dict[str,str]:
    return {"status" : "ok", "version": VERSION}

def get_order_or_404(order_id: str,repository: RepositoryDep) -> OrderRecord:
    order = repository.get(order_id)
    if order is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Order {order_id} not found",
        )
    return order


@v1_router.post(
    "/orders",
    response_model =  OrderResponse,
    status_code=status.HTTP_201_CREATED
)
def create_order(request: OrderCreate, response : Response,repository: RepositoryDep) -> OrderRecord:
    order = repository.create(request)
    response.headers["Location"] = f"/v1/orders/{order.order_id}"
    return order



@v1_router.get("/orders",response_model = list[OrderResponse])
def list_orders(
    response: Response,
    repository: RepositoryDep,
    status : OrderStatus | None =  None,
    limit : Annotated[int , Query(ge=1)] = 10,
    offset: Annotated[int, Query(ge=0)] = 0
) -> list[OrderRecord]:
    orders, total_count = repository.list_orders(status, limit, offset)
    response.headers["X-Total-Count"] = str(total_count)
    return orders

@v1_router.get("/orders/{order_id}", response_model=OrderResponse)
def get_order(order_id: str,repository: RepositoryDep) -> OrderRecord:
    return get_order_or_404(order_id)


@v1_router.delete(
    "/orders/{order_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
)
def cancel_order(order_id: str,repository: RepositoryDep) -> Response:
    order = get_order_or_404(order_id)

    if order.status == "IN_TRANSIT":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cannot cancel an order with a shipment in transit",
        )

    repository.remove(order_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)



app.include_router(v1_router)

