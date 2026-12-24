"""Shared fixtures: a tiny hand-built Synthea-like pool + query catalog + answer key,
so tests need no Synthea run.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from cqf_bench import answerkey, querycatalog, synthea


def _bundle(pid: str, gingivitis: bool, weight: float) -> dict:
    """One patient: Patient + pain Obs + weight Obs + (maybe) a gingivitis Condition and a
    Procedure whose reasonReference points at that Condition (for the semi-join query)."""
    cond_uuid = f"urn:uuid:cond-{pid}"
    entries = [
        {"fullUrl": f"urn:uuid:{pid}",
         "resource": {"resourceType": "Patient", "id": pid, "name": [{"family": "Doe"}]}},
        {"fullUrl": f"urn:uuid:obs-pain-{pid}",
         "resource": {"resourceType": "Observation", "id": f"obs-pain-{pid}",
                      "subject": {"reference": f"urn:uuid:{pid}"},
                      "code": {"coding": [{"system": answerkey.LOINC, "code": "72514-3"}]},
                      "valueQuantity": {"value": 3, "unit": "{score}"}}},
        {"fullUrl": f"urn:uuid:obs-wt-{pid}",
         "resource": {"resourceType": "Observation", "id": f"obs-wt-{pid}",
                      "subject": {"reference": f"urn:uuid:{pid}"},
                      "code": {"coding": [{"system": answerkey.LOINC, "code": "29463-7"}]},
                      "valueQuantity": {"value": weight, "unit": "kg"}}},
    ]
    if gingivitis:
        entries.append(
            {"fullUrl": cond_uuid,
             "resource": {"resourceType": "Condition", "id": f"cond-{pid}",
                          "subject": {"reference": f"urn:uuid:{pid}"},
                          "code": {"coding": [{"system": answerkey.SNOMED, "code": "66383009"}]}}})
        entries.append(
            {"fullUrl": f"urn:uuid:proc-{pid}",
             "resource": {"resourceType": "Procedure", "id": f"proc-{pid}",
                          "subject": {"reference": f"urn:uuid:{pid}"},
                          "reasonReference": [{"reference": cond_uuid}]}})
    return {"resourceType": "Bundle", "type": "transaction", "entry": entries}


@pytest.fixture
def mini_pool(tmp_path: Path):
    """(pool_dir, manifest) for a 3-patient normalized pool (uncompressed for speed)."""
    fhir = tmp_path / "fhir"
    fhir.mkdir()
    for pid, ging, wt in [("pA", True, 110.0), ("pB", False, 80.0), ("pC", True, 90.0)]:
        (fhir / f"{pid}.json").write_text(json.dumps(_bundle(pid, ging, wt)))
    out = tmp_path / "pool"
    man = synthea.compact_pool(fhir, out, fmt="ndjson")
    return out, man


@pytest.fixture
def answer_key(mini_pool):
    out, man = mini_pool
    return answerkey.tally(out, man)


@pytest.fixture
def catalog_dir(tmp_path: Path):
    d = tmp_path / "catalog"
    querycatalog.write_query_catalog(d)
    return d
