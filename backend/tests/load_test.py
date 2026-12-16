"""Lightweight async load benchmark for Knowly AI endpoints."""
import argparse
import asyncio
import statistics
import time

import httpx


async def run_load_test(base_url: str, concurrency: int, total_requests: int) -> None:
    sem = asyncio.Semaphore(concurrency)
    latencies: list[float] = []
    failures = 0

    async def hit(client: httpx.AsyncClient):
        nonlocal failures
        async with sem:
            start = time.perf_counter()
            try:
                resp = await client.get(f"{base_url.rstrip('/')}/api/health")
                if resp.status_code >= 400:
                    failures += 1
            except Exception:
                failures += 1
            latencies.append((time.perf_counter() - start) * 1000.0)

    wall_start = time.perf_counter()
    async with httpx.AsyncClient(timeout=10.0) as client:
        await asyncio.gather(*(hit(client) for _ in range(total_requests)))
    wall_ms = (time.perf_counter() - wall_start) * 1000.0

    latencies.sort()
    p95 = latencies[min(len(latencies) - 1, int(len(latencies) * 0.95))] if latencies else 0.0
    print(f"Requests: {total_requests}, Concurrency: {concurrency}, Failures: {failures}")
    print(f"Total time: {wall_ms:.1f} ms | Avg: {statistics.mean(latencies):.1f} ms | P95: {p95:.1f} ms")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    parser.add_argument("--concurrency", type=int, default=10)
    parser.add_argument("--requests", type=int, default=50)
    args = parser.parse_args()
    asyncio.run(run_load_test(args.url, args.concurrency, args.requests))
