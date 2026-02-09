"""Tests for AsyncTokenBucket rate limiter."""

import asyncio
import time

import pytest

from paper_ocr_notion.targets.rate_limiter import AsyncTokenBucket


class TestAsyncTokenBucket:
    @pytest.mark.asyncio
    async def test_initial_burst(self):
        bucket = AsyncTokenBucket(rate=10.0, capacity=3)
        # Should allow 3 immediate acquisitions (burst capacity)
        t0 = time.monotonic()
        for _ in range(3):
            await bucket.acquire()
        elapsed = time.monotonic() - t0
        assert elapsed < 0.1  # burst should be near-instant

    @pytest.mark.asyncio
    async def test_rate_limiting(self):
        bucket = AsyncTokenBucket(rate=10.0, capacity=1)
        t0 = time.monotonic()
        for _ in range(3):
            await bucket.acquire()
        elapsed = time.monotonic() - t0
        # 3 acquires at 10/s: first is immediate, next two need ~0.2s total
        assert elapsed >= 0.15

    @pytest.mark.asyncio
    async def test_refill_after_wait(self):
        bucket = AsyncTokenBucket(rate=100.0, capacity=2)
        # Drain bucket
        await bucket.acquire()
        await bucket.acquire()
        # Wait for refill
        await asyncio.sleep(0.05)
        # Should now have tokens again
        t0 = time.monotonic()
        await bucket.acquire()
        elapsed = time.monotonic() - t0
        assert elapsed < 0.05  # refilled tokens available

    @pytest.mark.asyncio
    async def test_capacity_not_exceeded(self):
        bucket = AsyncTokenBucket(rate=100.0, capacity=2)
        # Wait long time - tokens should cap at capacity
        await asyncio.sleep(0.1)
        t0 = time.monotonic()
        # Should get exactly 2 immediate
        await bucket.acquire()
        await bucket.acquire()
        elapsed = time.monotonic() - t0
        assert elapsed < 0.05

    @pytest.mark.asyncio
    async def test_concurrent_access(self):
        bucket = AsyncTokenBucket(rate=20.0, capacity=2)
        results = []

        async def acquire_and_record(idx: int):
            await bucket.acquire()
            results.append(idx)

        tasks = [acquire_and_record(i) for i in range(5)]
        await asyncio.gather(*tasks)
        assert len(results) == 5

    @pytest.mark.asyncio
    async def test_throughput_bounded(self):
        rate = 20.0
        bucket = AsyncTokenBucket(rate=rate, capacity=1)
        count = 0
        t0 = time.monotonic()
        while time.monotonic() - t0 < 0.5:
            await bucket.acquire()
            count += 1
        # Over 0.5s at 20/s, should be around 10-11 (1 initial + 0.5*20)
        assert count <= rate * 0.5 + 2  # small margin for timing
