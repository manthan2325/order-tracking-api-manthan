import argparse
import asyncio
import math
from time import perf_counter

import httpx


async def measure(base_url: str, rounds: int) -> None:
    async with httpx.AsyncClient(base_url=base_url, timeout=20) as client:
        for mode in ("blocking", "thread", "async"):
            samples = []
            for _ in range(rounds):
                tracking = [
                    asyncio.create_task(client.get(f"/tracking/{mode}/ORD-{index}"))
                    for index in range(20)
                ]
                await asyncio.sleep(0.02)
                start = perf_counter()
                health = await client.get("/health")
                samples.append((perf_counter() - start) * 1000)
                health.raise_for_status()
                for response in await asyncio.gather(*tracking):
                    response.raise_for_status()
            p95 = sorted(samples)[math.ceil(len(samples) * 0.95) - 1]
            print(f"{mode}: /health p95 = {p95:.1f} ms")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://127.0.0.1:8002")
    parser.add_argument("--rounds", type=int, default=10)
    args = parser.parse_args()
    if args.rounds < 1:
        parser.error("--rounds must be positive")
    asyncio.run(measure(args.base_url, args.rounds))
