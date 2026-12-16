
from dataclasses import dataclass
from decimal import Decimal
from itertools import count

from .models import OrderStatus , OrderCreate


@dataclass
class OrderRecord:
    order_id : str
    status: OrderStatus
    total : Decimal
    request : OrderCreate

class OrderRepository:

    def __init__(self) -> None:
        self._orders : dict[str,OrderRecord] = {}
        self._next_id = count(1001)

    def create(self, request: OrderCreate) -> OrderRecord:
        order = OrderRecord(
            order_id = f"ORD-{next(self._next_id)}",
            status="CREATED",
            total=request.total,
            request = request,
        )
        self._orders[order.order_id] = order
        return order

    def get(self,order_id : str) -> OrderRecord | None:
        return self._orders.get(order_id)

    def list_orders(
            self,
            status : OrderStatus | None,
            limit = int,
            offset = int,
    ) -> tuple[list[OrderRecord],int]:

        matching = [
            order
            for order in self._orders.values()
            if status is None or order.status == status
        ]
        return matching[offset : offset + limit], len(matching)

    def remove(self,order_id: str) -> None:
        del self._orders[order_id]

    
