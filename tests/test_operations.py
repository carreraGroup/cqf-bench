"""Operational measurement primitives."""
from __future__ import annotations

from cqf_bench.operations import measure_concurrent, measure_ingest
from cqf_bench.status import PASS


class FakeAdapter:
    def prepare(self, corpus_dir, manifest, progress):
        return {"resources": 10, "requests": 1}


def test_ingest_measurement_separates_operation_evidence(tmp_path):
    result = measure_ingest(FakeAdapter(), tmp_path, {"scale": 1}, fresh_requested=True)
    assert result["status"] == PASS
    assert result["resources"] == 10
    assert result["resources_per_second"] is not None
    assert result["fresh_requested"] is True
    assert "resource_use" in result


def test_concurrent_measurement_records_success_and_errors():
    def operation(index):
        if index == 2:
            raise RuntimeError("boom")
        return index

    result = measure_concurrent(operation, requests=4, concurrency=2)
    assert result["successful"] == 3
    assert result["errors"] == 1
    assert len(result["records"]) == 4
    assert result["throughput_per_second"] is not None
