import asyncio

import httpx

from tracking_api.couriers import CourierGateway


def test_one_timeout_keeps_the_other_courier_results():
    async def mock_courier(request: httpx.Request) -> httpx.Response:
        if request.url.host == "bluepost.test":
            raise httpx.ReadTimeout("simulated timeout", request=request)

        return httpx.Response(
            200,
            json={
                "status": "IN_TRANSIT",
                "last_update": "2026-11-22T09:30:00Z",
            },
        )

    async def run_test() -> None:
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(mock_courier)
        ) as client:
            gateway = CourierGateway(
                client=client,
                base_urls={
                    "swiftkart": "https://swiftkart.test",
                    "bluepost": "https://bluepost.test",
                    "dashline": "https://dashline.test",
                },
                timeout=2.0,
                limiter=asyncio.Semaphore(3),
            )

            results, errors = await gateway.fetch_all("ORD-1001")

        assert [result["courier"] for result in results] == [
            "swiftkart",
            "dashline",
        ]
        assert errors == [
            {"courier": "bluepost", "reason": "timeout after 2s"}
        ]

    asyncio.run(run_test())