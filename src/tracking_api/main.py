from fastapi import FastAPI

from .models import OrderCreate

VERSION = "0.1.0"
app = FastAPI(
    title = "Unified Order Tracking API",
    version = VERSION
)

@app.get("/health")
def health()  -> dict[str,str]:
    return {"status" : "ok", "version": VERSION}

@app.post("/v1/orders")
def validate_order(order : OrderCreate) -> dict[str,str]:
    return{
        "status" : "Validated",
        "payment_mode" : order.payment_mode,
        "total" : f"{order.total:.2f}"
    }

