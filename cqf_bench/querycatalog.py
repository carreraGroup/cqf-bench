"""Synthea-native query set — the CQL that executes the seed queries.

One CQL library (`BenchSynthea`) whose ``define``s (Q01…Q09) are the executable form of the
tally oracle in :mod:`cqf_bench.answerkey`, evaluated per-patient via ``Library/$evaluate``.
Each define is written against **real Synthea codes** at measured selectivity and mirrors the
Python predicate exactly, so engine results can be checked against the tally (and each other).

Emits FHIR ``Library`` (base64 CQL) + ``ValueSet`` + ``Measure`` resources for engine preload,
plus a binding (query id → expression + result_type + measure) the runner uses.
"""
from __future__ import annotations

import base64
import json
from pathlib import Path

from . import answerkey

LIBRARY_ID = "BenchSynthea"
# Version is stable across CQL edits: engines recompile on PUT (verified), and a benchmark
# can force a clean slate via the engine's cache-reset (see execute_synthea --reset-cache)
# rather than bumping this — the version is part of the published test artifact.
LIB_VERSION = "1.0.0"
VS_BASE = "http://cqf-bench/fhir/ValueSet"
VS_DENTAL_URL = f"{VS_BASE}/vs-dental"

# CQL — the executable twin of answerkey.seed_queries(). Define names == query ids.
CQL = f"""library {LIBRARY_ID} version '{LIB_VERSION}'
using FHIR version '4.0.1'
include FHIRHelpers version '4.0.1' called FHIRHelpers

codesystem loinc: '{answerkey.LOINC}'
codesystem snomed: '{answerkey.SNOMED}'

valueset "VS_Dental": '{VS_DENTAL_URL}'

context Patient

// Q01 simple code — pain score (LOINC 72514-3), ~100%
define "Q01": exists [Observation: Code '72514-3' from loinc]

// Q02 simple code — gingivitis (SNOMED 66383009), ~78%
define "Q02": exists [Condition: Code '66383009' from snomed]

// Q03 simple code — obesity BMI30+ (SNOMED 162864005), ~44%
define "Q03": exists [Condition: Code '162864005' from snomed]

// Q04 value threshold — body weight (29463-7) > 100 kg, ~8%
define "Q04":
  exists ([Observation: Code '29463-7' from loinc] O where (O.value as Quantity).value > 100)

// Q05 value-set count — Conditions in VS_Dental
define "Q05": Count([Condition: "VS_Dental"])

// Q06 reference semi-join — a Procedure whose reason is a VS_Dental Condition
define "Q06":
  exists (
    [Procedure] P
      with [Condition: "VS_Dental"] C
        such that exists (P.reasonReference R where EndsWith(R.reference, C.id))
  )

// Q07 anti-join — a VS_Dental Condition NOT referenced by any Procedure (inverse of Q06)
define "Q07":
  exists (
    [Condition: "VS_Dental"] C
      without [Procedure] P
        such that exists (P.reasonReference R where EndsWith(R.reference, C.id))
  )

// Q08 compound predicate — body weight > 50 kg AND status = final
define "Q08":
  exists ([Observation: Code '29463-7' from loinc] O
          where (O.value as Quantity).value > 50 and O.status = 'final')

// Q09 aggregate threshold — at least 30 Conditions
define "Q09": Count([Condition]) >= 30

// Boolean population wrapper for the count query, so it can drive a cohort
// $evaluate-measure (a patient is in the population iff the count is > 0).
define "Q05Pop": exists [Condition: "VS_Dental"]
"""

MEASURE_SCORING = "http://terminology.hl7.org/CodeSystem/measure-scoring"
MEASURE_POPULATION = "http://terminology.hl7.org/CodeSystem/measure-population"
# The boolean population expression a query's cohort Measure evaluates. Boolean queries use
# their own define; the count query uses its boolean wrapper.
_MEASURE_POP_EXPR = {"Q05": "Q05Pop"}


def measure_id(qid: str) -> str:
    return f"BenchMeasure{qid}"


def measure_population_expr(qid: str) -> str:
    return _MEASURE_POP_EXPR.get(qid, qid)


def measure_resources() -> list[dict]:
    """One cohort Measure per query — its initial-population is the query's boolean form,
    so `$evaluate-measure ...reportType=population` counts qualifying *patients*."""
    out = []
    for q in answerkey.seed_queries():
        mid = measure_id(q.id)
        out.append({
            "resourceType": "Measure",
            "id": mid,
            "url": f"http://cqf-bench/fhir/Measure/{mid}",
            "version": LIB_VERSION,
            "status": "active",
            "subjectCodeableConcept": {"coding": [
                {"system": "http://hl7.org/fhir/resource-types", "code": "Patient"}]},
            "library": [f"http://cqf-bench/fhir/Library/{LIBRARY_ID}"],
            "scoring": {"coding": [{"system": MEASURE_SCORING, "code": "cohort"}]},
            # HAPI/CQF Ruler requires element `id`s on group + population (HAPI-0389);
            # harmless for Blaze/Mercury.
            "group": [{"id": "group-1", "population": [{
                "id": "initial-population",
                "code": {"coding": [{"system": MEASURE_POPULATION, "code": "initial-population"}]},
                "criteria": {"language": "text/cql-identifier",
                             "expression": measure_population_expr(q.id)},
            }]}],
        })
    return out


def valueset_resources() -> list[dict]:
    codes = sorted(answerkey.VS_DENTAL)
    return [{
        "resourceType": "ValueSet",
        "id": "vs-dental",
        "url": VS_DENTAL_URL,
        "version": LIB_VERSION,
        "status": "active",
        "name": "BenchVSDental",
        "compose": {"include": [{"system": answerkey.SNOMED,
                                 "concept": [{"code": c} for c in codes]}]},
        "expansion": {"contains": [{"system": answerkey.SNOMED, "code": c} for c in codes]},
    }]


def library_resources() -> list[dict]:
    return [{
        "resourceType": "Library",
        "id": LIBRARY_ID,
        "url": f"http://cqf-bench/fhir/Library/{LIBRARY_ID}",
        "version": LIB_VERSION,
        # CQF Ruler resolves CQL source by matching Library.name to the `library <name>` decl.
        "name": LIBRARY_ID,
        "status": "active",
        "type": {"coding": [{"system": "http://terminology.hl7.org/CodeSystem/library-type",
                             "code": "logic-library"}]},
        "content": [{"contentType": "text/cql",
                     "data": base64.b64encode(CQL.encode("utf-8")).decode("ascii")}],
    }]


def queries() -> list[dict]:
    """Binding: {id, expression, result_type, description, measure}. From the tally."""
    return [
        {"id": q.id, "library": LIBRARY_ID, "expression": q.id,
         "result_type": q.result_type, "description": q.description,
         "measure": measure_id(q.id)}
        for q in answerkey.seed_queries()
    ]


def write_query_catalog(out: Path) -> dict:
    """Write libraries/ + valuesets/ + measures/ + querycatalog.json; return the binding."""
    out = Path(out)
    for sub in ("libraries", "valuesets", "measures"):
        (out / sub).mkdir(parents=True, exist_ok=True)
    libs = library_resources()
    vsets = valueset_resources()
    measures = measure_resources()
    for lib in libs:
        (out / "libraries" / f"{lib['id']}.json").write_text(json.dumps(lib, indent=2) + "\n")
    for vs in vsets:
        (out / "valuesets" / f"{vs['id']}.json").write_text(json.dumps(vs, indent=2) + "\n")
    for m in measures:
        (out / "measures" / f"{m['id']}.json").write_text(json.dumps(m, indent=2) + "\n")
    binding = {"library_version": LIB_VERSION, "queries": queries()}
    (out / "querycatalog.json").write_text(json.dumps(binding, indent=2) + "\n")
    from .artifacts import write_manifest
    artifact_manifest = write_manifest(out)
    return {
        "libraries": [f"libraries/{lib['id']}.json" for lib in libs],
        "valuesets": [f"valuesets/{vs['id']}.json" for vs in vsets],
        "measures": [f"measures/{m['id']}.json" for m in measures],
        "queries": binding["queries"],
        "artifact_set_id": artifact_manifest["artifact_set_id"],
    }
