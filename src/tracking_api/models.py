from decimal import Decimal
from typing import Literal, Self

from pydantic import AwareDatetime, BaseModel, Field, model_validator


class Address(BaseModel):
    line1: str = Field(min_length=3, max_length=120)
    city: str = Field(min_length=2)
    pincode: str = Field(pattern=r"^[1-9][0-9]{5}$")


class OrderItem(BaseModel):
    sku: str
    qty: int = Field(gt=0, le=20)
    unit_price: Decimal = Field(gt=0, decimal_places=2)


class OrderCreate(BaseModel):
    customer_name: str = Field(min_length=2, max_length=60)
    phone: str = Field(pattern=r"^[6-9][0-9]{9}$")
    address: Address
    items: list[OrderItem] = Field(min_length=1)
    payment_mode: Literal["COD", "PREPAID"]
    cod_amount: Decimal | None = None

    @property
    def total(self) -> Decimal:
        return sum(
            (item.qty * item.unit_price for item in self.items),
            Decimal("0.00"),
        )

    @model_validator(mode="after")
    def validate_payment(self) -> Self:
        if self.payment_mode == "COD":
            if self.cod_amount is None:
                raise ValueError("cod_amount is required for COD orders")
            if self.cod_amount != self.total:
                raise ValueError("cod_amount must equal the order total")
        elif "cod_amount" in self.model_fields_set:
            raise ValueError("cod_amount must be omitted for PREPAID orders")

        return self


ShipmentStatus = Literal[
    "CREATED", "PICKED_UP", "IN_TRANSIT", "OUT_FOR_DELIVERY", "DELIVERED", "CANCELLED"
]
OrderStatus = ShipmentStatus


class WebhookEvent(BaseModel):
    event_id: str = Field(min_length=1, max_length=128)
    awb: str = Field(min_length=1, max_length=128)
    status: ShipmentStatus
    occurred_at: AwareDatetime


class OrderResponse(BaseModel):
    order_id: str
    status: OrderStatus
    total: Decimal
