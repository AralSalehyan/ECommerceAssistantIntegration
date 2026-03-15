#!/usr/bin/env python3
from __future__ import annotations

import argparse
import asyncio
import sys
import time
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.adapters.commerce.base import ExecutionResult
from app.core.hitl import handle_confirm
from app.core.state.memory import MemoryStateBackend


class NoopAudit:
    async def write(self, **kwargs):
        return None


class SimulatedCommerce:
    def __init__(self, delay_ms: int):
        self.delay_ms = delay_ms
        self.call_count = 0

    async def execute_address_update(self, action_id: str, order_number: str, new_address: str):
        self.call_count += 1
        await asyncio.sleep(self.delay_ms / 1000)
        return ExecutionResult(success=True)


@dataclass(slots=True)
class BenchResult:
    total_requests: int
    success_count: int
    already_executed_count: int
    duration_seconds: float
    commerce_calls: int


async def _seed_pending(
    state: MemoryStateBackend,
    action_id: str,
    chat_id: int = 1,
    order_number: str = "#1",
    new_address: str = "Street 1, Munich, 80331",
) -> None:
    await state.set_pending(
        action_id,
        {
            "chat_id": chat_id,
            "type": "ADDRESS_UPDATE",
            "order_number": order_number,
            "new_address": new_address,
            "expires_at": time.time() + 3600,
            "created_at": time.time(),
        },
        ttl_seconds=3600,
    )


async def benchmark_unique(actions: int, concurrency: int, delay_ms: int) -> BenchResult:
    state = MemoryStateBackend()
    audit = NoopAudit()
    commerce = SimulatedCommerce(delay_ms=delay_ms)

    for i in range(actions):
        await _seed_pending(state, f"a-{i}", order_number=f"#{1000+i}")

    sem = asyncio.Semaphore(concurrency)
    responses: list[str] = []

    async def worker(action_id: str):
        async with sem:
            msg = await handle_confirm(1, f"CONFIRM {action_id}", state, commerce, audit)
            responses.append(msg)

    started = time.perf_counter()
    await asyncio.gather(*(worker(f"a-{i}") for i in range(actions)))
    elapsed = time.perf_counter() - started

    success_msg = "Address update confirmed and applied successfully."
    already_msg = "This action was already executed."
    return BenchResult(
        total_requests=len(responses),
        success_count=sum(1 for r in responses if r == success_msg),
        already_executed_count=sum(1 for r in responses if r == already_msg),
        duration_seconds=elapsed,
        commerce_calls=commerce.call_count,
    )


async def benchmark_duplicate(requests: int, concurrency: int, delay_ms: int) -> BenchResult:
    state = MemoryStateBackend()
    audit = NoopAudit()
    commerce = SimulatedCommerce(delay_ms=delay_ms)
    action_id = "shared-action"
    await _seed_pending(state, action_id)

    sem = asyncio.Semaphore(concurrency)
    responses: list[str] = []

    async def worker():
        async with sem:
            msg = await handle_confirm(1, f"CONFIRM {action_id}", state, commerce, audit)
            responses.append(msg)

    started = time.perf_counter()
    await asyncio.gather(*(worker() for _ in range(requests)))
    elapsed = time.perf_counter() - started

    success_msg = "Address update confirmed and applied successfully."
    already_msg = "This action was already executed."
    return BenchResult(
        total_requests=len(responses),
        success_count=sum(1 for r in responses if r == success_msg),
        already_executed_count=sum(1 for r in responses if r == already_msg),
        duration_seconds=elapsed,
        commerce_calls=commerce.call_count,
    )


def _print_result(title: str, result: BenchResult) -> None:
    rps = result.total_requests / result.duration_seconds if result.duration_seconds > 0 else 0.0
    print(f"\n{title}")
    print(f"  Requests: {result.total_requests}")
    print(f"  Success: {result.success_count}")
    print(f"  Already executed: {result.already_executed_count}")
    print(f"  Commerce calls: {result.commerce_calls}")
    print(f"  Duration: {result.duration_seconds:.3f}s")
    print(f"  Throughput: {rps:.2f} req/s")


async def main_async(args: argparse.Namespace) -> None:
    unique = await benchmark_unique(
        actions=args.unique_actions,
        concurrency=args.concurrency,
        delay_ms=args.delay_ms,
    )
    _print_result("Unique action benchmark", unique)

    duplicate = await benchmark_duplicate(
        requests=args.duplicate_requests,
        concurrency=args.concurrency,
        delay_ms=args.delay_ms,
    )
    _print_result("Duplicate confirm benchmark (idempotency stress)", duplicate)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Load test HITL confirm flow under concurrency.")
    parser.add_argument("--unique-actions", type=int, default=200)
    parser.add_argument("--duplicate-requests", type=int, default=100)
    parser.add_argument("--concurrency", type=int, default=40)
    parser.add_argument("--delay-ms", type=int, default=10)
    return parser.parse_args()


if __name__ == "__main__":
    asyncio.run(main_async(parse_args()))
