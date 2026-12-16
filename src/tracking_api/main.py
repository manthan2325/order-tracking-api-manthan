from fastapi import FastAPI ,status, Response,Query ,HTTPException
from typing import Annotated
from .models import OrderCreate, OrderResponse, OrderStatus
from .repository import OrderRecord ,OrderRepository

VERSION = "0.1.0"
app = FastAPI(
    title = "Unified Order Tracking API",
    version = VERSION
)
repository =OrderRepository()

@app.get("/health")
def health()  -> dict[str,str]:
    return {"status" : "ok", "version": VERSION}

def get_order_or_404(order_id: str) -> OrderRecord:
    order = repository.get(order_id)
    if order is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Order {order_id} not found",
        )
    return order


@app.post(
    "/v1/orders",
    response_model =  OrderResponse,
    status_code=status.HTTP_201_CREATED
)
def create_order(request: OrderCreate, response : Response) -> OrderRecord:
    order = repository.create(request)
    response.headers["Location"] = f"/v1/orders/{order.order_id}"
    return order



@app.get("/v1/orders",response_model = list[OrderResponse])
def list_orders(
    response: Response,
    status : OrderStatus | None =  None,
    limit : Annotated[int , Query(ge=1)] = 10,
    offset: Annotated[int, Query(ge=0)] = 0
) -> list[OrderRecord]:
    orders, total_count = repository.list_orders(status, limit, offset)
    response.headers["X-Total-Count"] = str(total_count)
    return orders

@app.get("/v1/orders/{order_id}", response_model=OrderResponse)
def get_order(order_id: str) -> OrderRecord:
    return get_order_or_404(order_id)


@app.delete(
    "/v1/orders/{order_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
)
def cancel_order(order_id: str) -> Response:
    order = get_order_or_404(order_id)

    if order.status == "IN_TRANSIT":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cannot cancel an order with a shipment in transit",
        )

    repository.remove(order_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)

    