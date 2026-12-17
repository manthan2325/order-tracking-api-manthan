from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from itertools import count
from threading import Lock

from .models import OrderStatus, OrderCreate, WebhookEvent


@dataclass
class OrderRecord:
    order_id: str
    status: OrderStatus
    total: Decimal
    request: OrderCreate
    last_courier_update: datetime | None = None


class OrderRepository:

    def __init__(self) -> None:
        self._orders: dict[str, OrderRecord] = {}
        self._next_id = count(1001)
        self._shipment_orders: dict[str, str] = {}
        self._webhook_events: set[str] = set()
        self._webhook_lock = Lock()

    def create(self, request: OrderCreate) -> OrderRecord:
        order = OrderRecord(
            order_id=f"ORD-{next(self._next_id)}",
            status="CREATED",
            total=request.total,
            request=request,
        )
        self._orders[order.order_id] = order
        return order

    def get(self, order_id: str) -> OrderRecord | None:
        return self._orders.get(order_id)

    def list_orders(
        self,
        status: OrderStatus | None,
        limit=int,
        offset=int,
    ) -> tuple[list[OrderRecord], int]:

        matching = [
            order
            for order in self._orders.values()
            if status is None or order.status == status
        ]
        return matching[offset : offset + limit], len(matching)

    def remove(self, order_id: str) -> None:
        with self._webhook_lock:
            self._orders.pop(order_id, None)
            self._shipment_orders = {
                awb: owner
                for awb, owner in self._shipment_orders.items()
                if owner != order_id
            }

    def register_shipment(self, order_id: str, awb: str) -> None:
        # Associate a courier AWB with an existing order at booking time.
        with self._webhook_lock:
            if order_id not in self._orders:
                raise KeyError(order_id)
            owner = self._shipment_orders.setdefault(awb, order_id)
            if owner != order_id:
                raise ValueError("AWB is already registered to another order")

    def queue_webhook(self, event: WebhookEvent) -> bool:
        # Reserve before scheduling; False means duplicate.
        with self._webhook_lock:
            if event.event_id in self._webhook_events:
                return False
            if event.awb not in self._shipment_orders:
                raise KeyError(event.awb)
            self._webhook_events.add(event.event_id)
            return True

    def apply_webhook(self, event: WebhookEvent) -> None:
        with self._webhook_lock:
            order_id = self._shipment_orders.get(event.awb)
            order = self._orders.get(order_id) if order_id is not None else None
            if order is None:
                return
            if (
                order.last_courier_update is not None
                and event.occurred_at <= order.last_courier_update
            ):
                return
            order.status = event.status
            order.last_courier_update = event.occurred_at
