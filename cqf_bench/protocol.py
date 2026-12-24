"""Run-protocol validation and timing summaries."""
from __future__ import annotations

import math
import statistics
from typing import Any


def validate(*, timeout_seconds: float, repetitions: int, warmups: int,
             cache_state: str) -> dict[str, Any]:
    if timeout_seconds <= 0:
        raise ValueError("timeout_seconds must be > 0")
    if repetitions < 1:
        raise ValueError("repetitions must be >= 1")
    if warmups < 0:
        raise ValueError("warmups must be >= 0")
    if not cache_state:
        raise ValueError("cache_state must be declared")
    return {
        "timeout_seconds": float(timeout_seconds),
        "repetitions": int(repetitions),
        "warmups": int(warmups),
        "cache_state": cache_state,
    }


def summarize(samples: list[float]) -> dict[str, float | None]:
    """Return reproducible timing summaries in seconds."""
    if not samples:
        return {"count": 0, "min": None, "mean": None, "p50": None,
                "p95": None, "p99": None, "max": None}
    values = sorted(float(v) for v in samples)

    def percentile(p: float) -> float:
        return values[max(0, min(len(values) - 1, math.ceil(p * len(values)) - 1))]

    return {
        "count": len(values), "min": values[0],
        "mean": statistics.mean(values), "p50": percentile(0.50),
        "p95": percentile(0.95), "p99": percentile(0.99), "max": values[-1],
    }
