import asyncio
import random
from typing import Literal

from fastapi import FastAPI, HTTPException
from pydantic import Field
from pydantic_settings import BaseSettings


class FakeCourierSettings(BaseSettings):
    fake_courier_delay_seconds: float = Field(default=0.1, ge=0)
    fake_courier_failure_rate: float = Field(default=0.0, ge=0, le=1)


app = FastAPI(title="Fake couriers")
settings = FakeCourierSettings()

STATUSES = {
    "swiftkart": "IN_TRANSIT",
    "bluepost": "IN_TRANSIT",
    "dashline": "OUT_FOR_DELIVERY",
}


@app.get("/{courier}/tracking/{order_id}")
async def tracking(
    courier: Literal["swiftkart", "bluepost", "dashline"], order_id: str
) -> dict[str, str]:
    await asyncio.sleep(settings.fake_courier_delay_seconds)
    if random.random() < settings.fake_courier_failure_rate:
        raise HTTPException(503, "Simulated courier outage")
    return {
        "status": STATUSES[courier],
        "last_update": "2026-11-22T11:05:00Z",
    }
