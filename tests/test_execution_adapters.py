"""REST and native execution surfaces keep separate contracts."""
from __future__ import annotations

from cqf_bench.execution_adapters import NativeExecutionAdapter, make_execution_adapter
from cqf_bench.loading import EngineConfig


def test_native_adapter_uses_client_without_http():
    class Client:
        def evaluate_patient(self, library, expression, patient_id):
            return True

        def evaluate_population(self, measure, parameters):
            return 4

    adapter = make_execution_adapter(
        EngineConfig(name="native", base_url="", adapter="native-sdk"), native_client=Client()
    )
    assert isinstance(adapter, NativeExecutionAdapter)
    assert adapter.evaluate_patient("L", "Q01", "p1")[0] == 200
    assert adapter.evaluate_population("M", {})[1] == 4
