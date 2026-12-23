"""Run-protocol validation and timing summaries."""
from __future__ import annotations

import pytest

from cqf_bench.protocol import summarize, validate


def test_protocol_and_percentiles():
    protocol = validate(timeout_seconds=10, repetitions=3, warmups=1, cache_state="warm")
    assert protocol["repetitions"] == 3
    summary = summarize([3.0, 1.0, 2.0, 4.0])
    assert summary["count"] == 4
    assert summary["p50"] == 2.0
    assert summary["p95"] == 4.0


def test_protocol_rejects_invalid_values():
    with pytest.raises(ValueError):
        validate(timeout_seconds=0, repetitions=1, warmups=0, cache_state="cold")
    with pytest.raises(ValueError):
        validate(timeout_seconds=1, repetitions=0, warmups=0, cache_state="cold")
