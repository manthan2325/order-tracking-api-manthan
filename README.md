### Order API

## M07: Fake couriers and the blocking trap

Install the service and the pinned Project 1 client for the demonstration.

```bash
python -m pip install -e . -r fake_couriers/requirements-demo.txt
```

Run these in separate terminals, using a single worker for each service.

```bash
python -m uvicorn fake_couriers.app:app --port 8001
python -m uvicorn fake_couriers.blocking_demo:app --port 8002
python -m fake_couriers.benchmark --rounds 10
```

The benchmark sends 20 concurrent tracking requests and times a health probe
during each burst. It compares the synchronous Project 1 client used directly
inside an async handler, the same call sent to a worker with `asyncio.to_thread`,
and the shared HTTPX async client. The demo server is separate from the main API.

Set `FAKE_COURIER_DELAY_SECONDS` and `FAKE_COURIER_FAILURE_RATE` (0 to 1)
before launching the fake server to change latency and outage frequency. To
point the main API at the fake partners, configure `SWIFTKART_BASE_URL`,
`BLUEPOST_BASE_URL`, and `DASHLINE_BASE_URL` as
`http://127.0.0.1:8001/swiftkart`, `http://127.0.0.1:8001/bluepost`, and
`http://127.0.0.1:8001/dashline` respectively.

Measured locally over 10 rounds with 20 tracking requests per round and a
100 ms fake courier delay:

| Mode | Health p95 |
| --- | ---: |
| Synchronous call in async route | 2,083.4 ms |
| Synchronous call in worker thread | 27.3 ms |
| Native async HTTPX | 43.3 ms |

Both nonblocking modes kept health probes responsive. Their relative timings
vary with scheduling and network overhead.

## M08: Signed courier webhooks

`POST /v1/webhooks/courier` uses the courier signature as its credential.
Sign the exact request bytes with HMAC-SHA256 using `WEBHOOK_SECRET` and pass
`X-Signature: sha256=<hex digest>`. A different JSON encoding produces a
different signature. Invalid signatures return 401, invalid event data returns
422, and an unknown AWB returns 404.

When a shipment is associated with an order, call
`repository.register_shipment(order_id, awb)` from the booking integration.
This milestone supplies the in-memory association but does not add booking
HTTP endpoints. An accepted event receives 202 and updates the order in a
background task. A repeated event ID receives 202 with `duplicate: true`;
older updates leave newer tracking state intact. Orders, associations, and
event IDs live in one server process and are cleared on restart.
