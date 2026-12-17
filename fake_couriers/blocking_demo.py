import asyncio
import os
from contextlib import asynccontextmanager
from typing import Literal
from urllib.parse import quote

import httpx
from courier_client.client import FastShipClient
from fastapi import FastAPI, Request

BASE_URL = os.getenv("DEMO_COURIER_URL", "http://127.0.0.1:8001/swiftkart")


@asynccontextmanager
async def lifespan(app: FastAPI):
    async with httpx.AsyncClient(base_url=BASE_URL, timeout=2.0) as client:
        app.state.client = client
        yield


app = FastAPI(title="Blocking trap demonstration", lifespan=lifespan)


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


def fetch_sync(path: str) -> dict:
    # One synchronous session per call, so worker threads never share a session.
    with FastShipClient(BASE_URL, token="local-demo-only", timeout=(2, 2)) as client:
        response = client.get(path)
        response.raise_for_status()
        return response.json()


@app.get("/tracking/{mode}/{order_id}")
async def track(
    mode: Literal["blocking", "thread", "async"], order_id: str, request: Request
) -> dict:
    path = f"tracking/{quote(order_id, safe='')}"
    if mode == "blocking":
        return fetch_sync(path)
    if mode == "thread":
        return await asyncio.to_thread(fetch_sync, path)
    response = await request.app.state.client.get(path)
    response.raise_for_status()
    return response.json()
