"""Result normalization preserves material semantics."""
from cqf_bench.normalization import normalize_measure_report, normalize_parameters


def test_normalize_parameters_preserves_scalar_null_resource_and_parts():
    result = normalize_parameters({"resourceType": "Parameters", "parameter": [
        {"name": "x", "valueInteger": 2},
        {"name": "unknown", "valueString": None},
        {"name": "nested", "part": [{"name": "unit", "valueString": "kg"}]},
    ]})
    assert result["parameters"][0]["values"]["valueInteger"] == 2
    assert result["parameters"][1]["values"]["valueString"] is None
    assert result["parameters"][2]["parts"][0]["name"] == "unit"


def test_normalize_measure_report_preserves_groups_strata_and_counts():
    result = normalize_measure_report({"resourceType": "MeasureReport", "group": [{
        "id": "g1", "population": [{"id": "ip", "code": {"coding": [{"code": "initial-population"}]}, "count": 4}],
        "stratifier": [{"code": {"text": "gender"}, "stratum": [{"value": {"text": "female"}, "population": [{"count": 2}]}]}],
    }]})
    assert result["groups"][0]["populations"][0]["count"] == 4
    assert result["groups"][0]["stratifier"][0]["code"]["text"] == "gender"
