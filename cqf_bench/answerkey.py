"""Answer-key tally — the correctness oracle.

Computes, in one streaming pass over a Synthea pool, each query's:
  * ``per_patient``: {pool patient id → value}  (drives per-patient Library/$evaluate)
  * ``population_count``: number of qualifying patients (drives $evaluate-measure)

The values are computed here in Python (the *tally* oracle). In Phase B these are
cross-checked against ≥2 real engines evaluating the equivalent CQL (*differential*).
Query predicates are deliberately kept **tally-able** (membership, value thresholds,
simple intra-patient reference joins) so the oracle stays trustworthy and the resulting
answer key composes: ``population_count(k·pool) == k · population_count(pool)``.

Query set — chosen to span the measured selectivity spectrum of the tiny pool and to
exercise distinct CQL shapes:
  Q01 exists LOINC 72514-3 (pain score)           ~100%   boolean, simple code
  Q02 exists SNOMED 66383009 (gingivitis)          ~78%   boolean, simple code
  Q03 exists SNOMED 162864005 (obesity BMI30+)     ~44%   boolean, simple code
  Q04 exists body weight (29463-7) > 100 kg         ~8%   boolean, value threshold
  Q05 count Conditions with code in VS_dental       n/a   count,  value-set retrieve
  Q06 exists Procedure whose reason is a VS_dental   —    boolean, reference semi-join
      Condition
  Q07 exists VS_dental Condition with no Procedure   —    boolean, reference anti-join
  Q08 exists body weight > 50 kg and status final    —    boolean, compound predicate
  Q09 at least 30 Conditions                         —    boolean, aggregate threshold

Q07-Q09 are novel operators beyond the fixture-backed set (see docs/CQL_BENCHMARK_SPEC.md).
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from .synthea import iter_pool_patients

ANSWERKEY_VERSION = "tally-v1"

LOINC = "http://loinc.org"
SNOMED = "http://snomed.info/sct"

# a small value set used by the count + join queries (dental-ish conditions)
VS_DENTAL = {"66383009", "18718003", "109570002"}  # gingivitis, gingival disease, caries


@dataclass
class Query:
    id: str
    description: str
    result_type: str  # "boolean" | "count"
    fn: Callable[[list[dict]], object]


# ---- predicate helpers -----------------------------------------------------
def _codes(res: dict, field: str = "code") -> list[tuple[str, str]]:
    cc = res.get(field) or {}
    return [(c.get("system"), str(c.get("code"))) for c in (cc.get("coding") or [])]


def _by_id(resources: list[dict]) -> dict[str, dict]:
    return {f"{r['resourceType']}/{r['id']}": r for r in resources if "id" in r}


def q_exists_code(rtype: str, code: str, system: str | None = None):
    def fn(resources: list[dict]) -> bool:
        for r in resources:
            if r.get("resourceType") == rtype:
                for sys, c in _codes(r):
                    if c == code and (system is None or sys == system):
                        return True
        return False
    return fn


def q_exists_obs_value_gt(code: str, threshold: float):
    def fn(resources: list[dict]) -> bool:
        for r in resources:
            if r.get("resourceType") != "Observation":
                continue
            if any(c == code for _s, c in _codes(r)):
                v = (r.get("valueQuantity") or {}).get("value")
                if isinstance(v, (int, float)) and v > threshold:
                    return True
        return False
    return fn


def q_count_condition_in_vs(vs: set[str]):
    def fn(resources: list[dict]) -> int:
        n = 0
        for r in resources:
            if r.get("resourceType") == "Condition":
                if any(c in vs for _s, c in _codes(r)):
                    n += 1
        return n
    return fn


def q_exists_procedure_reason_in_vs(vs: set[str]):
    """Semi-join: a Procedure whose reasonReference resolves (within the patient) to a
    Condition whose code is in ``vs``."""
    def fn(resources: list[dict]) -> bool:
        index = _by_id(resources)
        for r in resources:
            if r.get("resourceType") != "Procedure":
                continue
            for rr in r.get("reasonReference") or []:
                ref = rr.get("reference")
                target = index.get(ref) if isinstance(ref, str) else None
                if target is not None and target.get("resourceType") == "Condition":
                    if any(c in vs for _s, c in _codes(target)):
                        return True
        return False
    return fn


def _procedure_reason_refs(resources: list[dict]) -> set[str]:
    refs: set[str] = set()
    for r in resources:
        if r.get("resourceType") == "Procedure":
            for rr in r.get("reasonReference") or []:
                ref = rr.get("reference")
                if isinstance(ref, str):
                    refs.add(ref)
    return refs


def q_exists_vs_condition_without_procedure(vs: set[str]):
    """Anti-join (inverse of the semi-join): a ``vs`` Condition NOT referenced by any Procedure."""
    def fn(resources: list[dict]) -> bool:
        referenced = _procedure_reason_refs(resources)
        for r in resources:
            if r.get("resourceType") == "Condition" and any(c in vs for _s, c in _codes(r)):
                if f"Condition/{r.get('id')}" not in referenced:
                    return True
        return False
    return fn


def q_exists_obs_value_gt_and_status(code: str, threshold: float, status: str):
    """Compound predicate: an Observation with ``code``, value > ``threshold``, AND ``status``."""
    def fn(resources: list[dict]) -> bool:
        for r in resources:
            if r.get("resourceType") != "Observation" or r.get("status") != status:
                continue
            if any(c == code for _s, c in _codes(r)):
                v = (r.get("valueQuantity") or {}).get("value")
                if isinstance(v, (int, float)) and v > threshold:
                    return True
        return False
    return fn


def q_count_ge(rtype: str, n: int):
    """Aggregate threshold: at least ``n`` resources of ``rtype``."""
    def fn(resources: list[dict]) -> bool:
        return sum(1 for r in resources if r.get("resourceType") == rtype) >= n
    return fn


def seed_queries() -> list[Query]:
    return [
        Query("Q01", "exists Observation pain score (LOINC 72514-3)", "boolean",
              q_exists_code("Observation", "72514-3", LOINC)),
        Query("Q02", "exists Condition gingivitis (SNOMED 66383009)", "boolean",
              q_exists_code("Condition", "66383009", SNOMED)),
        Query("Q03", "exists Condition obesity BMI30+ (SNOMED 162864005)", "boolean",
              q_exists_code("Condition", "162864005", SNOMED)),
        Query("Q04", "exists body weight (29463-7) > 100 kg", "boolean",
              q_exists_obs_value_gt("29463-7", 100.0)),
        Query("Q05", "count Conditions in VS_dental", "count",
              q_count_condition_in_vs(VS_DENTAL)),
        Query("Q06", "exists Procedure whose reason is a VS_dental Condition", "boolean",
              q_exists_procedure_reason_in_vs(VS_DENTAL)),
        # Novel CQF Bench operators beyond the fixture-backed set — anti-join, compound, aggregate.
        Query("Q07", "exists VS_dental Condition NOT referenced by a Procedure (anti-join)",
              "boolean", q_exists_vs_condition_without_procedure(VS_DENTAL)),
        Query("Q08", "exists body weight (29463-7) > 50 kg AND status = final (compound)",
              "boolean", q_exists_obs_value_gt_and_status("29463-7", 50.0, "final")),
        Query("Q09", "at least 30 Conditions (aggregate threshold)", "boolean",
              q_count_ge("Condition", 30)),
    ]


def _qualifies(result_type: str, value: object) -> bool:
    if result_type == "boolean":
        return bool(value)
    return isinstance(value, (int, float)) and value > 0  # count


def tally(pool_dir: Path, manifest: dict, queries: list[Query] | None = None) -> dict:
    """One pass over the pool → per-query {result_type, population_count, per_patient}."""
    queries = queries or seed_queries()
    out = {
        q.id: {"description": q.description, "result_type": q.result_type,
               "population_count": 0, "per_patient": {}}
        for q in queries
    }
    for lines in iter_pool_patients(pool_dir, manifest):
        resources = [json.loads(ln) for ln in lines]
        pid = next((r["id"] for r in resources if r.get("resourceType") == "Patient"), None)
        if pid is None:
            continue
        for q in queries:
            value = q.fn(resources)
            out[q.id]["per_patient"][pid] = value
            if _qualifies(q.result_type, value):
                out[q.id]["population_count"] += 1
    return {
        "version": ANSWERKEY_VERSION,
        "pool_sha256": manifest.get("pool_sha256"),
        "pool_scale": manifest.get("scale"),
        "queries": out,
    }
