"""Operational workload measurement primitives."""
from __future__ import annotations

import platform
import resource
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any, Callable

from .loading import LoadAdapter
from .status import ERROR, PASS


def _resource_snapshot() -> dict[str, Any]:
    usage = resource.getrusage(resource.RUSAGE_SELF)
    # macOS reports ru_maxrss in bytes; Linux reports KiB.
    rss_bytes = int(usage.ru_maxrss if platform.system() == "Darwin" else usage.ru_maxrss * 1024)
    return {"user_cpu_seconds": usage.ru_utime, "system_cpu_seconds": usage.ru_stime,
            "max_rss_bytes": rss_bytes}


def measure_ingest(adapter: LoadAdapter, corpus_dir: Path, manifest: dict[str, Any], *,
                   fresh_requested: bool = False) -> dict[str, Any]:
    """Measure preparation/ingest with no query work in the timed window."""
    before = _resource_snapshot()
    started = time.perf_counter()
    try:
        stats = adapter.prepare(corpus_dir, manifest, lambda _n, _phase: None)
        status = PASS
        error = None
    except Exception as exc:  # noqa: BLE001
        stats = {}
        status = ERROR
        error = str(exc)
    elapsed = time.perf_counter() - started
    after = _resource_snapshot()
    resources = int(stats.get("resources", 0))
    return {
        "workload": "ingest",
        "status": status,
        "fresh_requested": fresh_requested,
        "seconds": elapsed,
        "resources": resources,
        "resources_per_second": resources / elapsed if elapsed and resources else None,
        "adapter_stats": stats,
        "resource_use": {
            "user_cpu_seconds": after["user_cpu_seconds"] - before["user_cpu_seconds"],
            "system_cpu_seconds": after["system_cpu_seconds"] - before["system_cpu_seconds"],
            "max_rss_bytes": max(before["max_rss_bytes"], after["max_rss_bytes"]),
        },
        "error": error,
    }


def measure_concurrent(operation: Callable[[int], Any], *, requests: int,
                       concurrency: int) -> dict[str, Any]:
    """Run independent operations concurrently and retain every result/error."""
    if requests < 1 or concurrency < 1:
        raise ValueError("requests and concurrency must be >= 1")
    started = time.perf_counter()
    records: list[dict[str, Any]] = []

    def one(index: int) -> dict[str, Any]:
        t0 = time.perf_counter()
        try:
            value = operation(index)
            return {"index": index, "status": PASS, "seconds": time.perf_counter() - t0,
                    "result": value}
        except Exception as exc:  # noqa: BLE001
            return {"index": index, "status": ERROR, "seconds": time.perf_counter() - t0,
                    "error": str(exc)}

    with ThreadPoolExecutor(max_workers=concurrency) as pool:
        futures = [pool.submit(one, i) for i in range(requests)]
        for future in as_completed(futures):
            records.append(future.result())
    records.sort(key=lambda row: row["index"])
    elapsed = time.perf_counter() - started
    successful = sum(row["status"] == PASS for row in records)
    latencies = sorted(row["seconds"] for row in records if row["status"] == PASS)

    def percentile(p: float) -> float | None:
        if not latencies:
            return None
        return latencies[max(0, min(len(latencies) - 1, int(p * len(latencies) + 0.999999) - 1))]

    return {
        "workload": "concurrent",
        "requests": requests,
        "concurrency": concurrency,
        "seconds": elapsed,
        "throughput_per_second": successful / elapsed if elapsed else None,
        "successful": successful,
        "errors": requests - successful,
        "latency_seconds": {"p50": percentile(0.50), "p95": percentile(0.95),
                             "p99": percentile(0.99)},
        "records": records,
    }
