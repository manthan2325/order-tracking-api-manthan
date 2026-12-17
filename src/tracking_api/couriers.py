import asyncio
from urllib.parse import quote

import httpx
from pydantic import BaseModel, ValidationError


class CourierTracking(BaseModel):
    status: str
    last_update: str


class CourierCallFailed(Exception):
    pass


class CourierGateway:
    def __init__(
        self,
        client: httpx.AsyncClient,
        base_urls: dict[str, str],
        timeout: float,
        limiter: asyncio.Semaphore,
    ) -> None:
        self.client = client
        self.base_urls = base_urls
        self.timeout = timeout
        self.limiter = limiter

    async def fetch_one(
        self, base_url: str, order_id: str
    ) -> CourierTracking:
        safe_id = quote(order_id, safe="")
        url = f"{base_url.rstrip('/')}/tracking/{safe_id}"

        async with self.limiter:
            try:
                response = await asyncio.wait_for(
                    self.client.get(url),
                    timeout=self.timeout,
                )
                response.raise_for_status()
            except (TimeoutError, httpx.TimeoutException) as exc:
                raise CourierCallFailed(
                    f"timeout after {self.timeout:g}s"
                ) from exc
            except httpx.HTTPStatusError as exc:
                raise CourierCallFailed(
                    f"HTTP {exc.response.status_code}"
                ) from exc
            except httpx.RequestError as exc:
                raise CourierCallFailed("courier connection failed") from exc

        try:
            return CourierTracking.model_validate_json(response.content)
        except ValidationError as exc:
            raise CourierCallFailed("invalid tracking response") from exc

    async def fetch_all(
        self, order_id: str
    ) -> tuple[list[dict[str, str]], list[dict[str, str]]]:
        outcomes = await asyncio.gather(
            *(
                self.fetch_one(base_url, order_id)
                for base_url in self.base_urls.values()
            ),
            return_exceptions=True,
        )

        results = []
        errors = []

        for courier, outcome in zip(self.base_urls, outcomes):
            if isinstance(outcome, CourierCallFailed):
                errors.append({"courier": courier, "reason": str(outcome)})
            elif isinstance(outcome, BaseException):
                raise outcome
            else:
                results.append(
                    {"courier": courier, **outcome.model_dump()}
                )

        return results, errors