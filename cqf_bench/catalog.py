"""Scenario catalog — the CAP test definitions that make `generate` execute-ready.

One source of truth for: the ValueSets, the CQL libraries, the ~35 capability
scenarios (CAP01, CAP02-L/M/H, …), and the exact per-archetype expected answers
derived from the corpus design (docs/DESIGN_CORPUS_AND_TESTS.md §3).

`generate.py` consumes this to emit corpus/valuesets, corpus/libraries,
corpus/expected, the per-archetype inline data templates, and the scenario list
in the manifest. CQL correctness is validated at execute time.
"""
from __future__ import annotations

import base64
import json
from pathlib import Path

import yaml

from cqf_bench import corpus as C

VS_BASE = "http://cqf-bench/fhir/ValueSet"
LIB_VERSION = "1.0.0"

# Nested code bands (must match cqf_bench.corpus.BAND_CODES).
_HYP = C.BAND_CODES["L"][0]
_DIA = C.BAND_CODES["M"][0]
_AST = C.BAND_CODES["H"][0]
VS_CODES = {
    "low": [_HYP],
    "med": [_HYP, _DIA],
    "high": [_HYP, _DIA, _AST],
}


def valueset_resources() -> list[dict]:
    out = []
    for band, codes in VS_CODES.items():
        contains = [{"system": C.SNOMED, "code": c} for c in codes]
        out.append({
            "resourceType": "ValueSet",
            "id": f"vs-{band}",
            "url": f"{VS_BASE}/vs-{band}",
            "version": LIB_VERSION,
            "status": "active",
            "name": f"BenchVS{band.capitalize()}",
            "compose": {"include": [{"system": C.SNOMED, "concept": [{"code": c} for c in codes]}]},
            "expansion": {"contains": contains},
        })
    return out


_VS_DECL = (
    f"valueset \"VS Low\": '{VS_BASE}/vs-low'\n"
    f"valueset \"VS Med\": '{VS_BASE}/vs-med'\n"
    f"valueset \"VS High\": '{VS_BASE}/vs-high'\n"
)
_HEADER = "using FHIR version '4.0.1'\ninclude FHIRHelpers version '4.0.1' called FHIRHelpers\n"
_PATIENT_REF = "'Patient/' + Patient.id.value"

# CQL libraries — one per family; band variants are separate defines in one library.
LIBRARIES: dict[str, str] = {
    "BenchCAP01": f"""library BenchCAP01 version '{LIB_VERSION}'
{_HEADER}context Patient
define "CountAll": Count([Condition])
""",
    "BenchCAP02": f"""library BenchCAP02 version '{LIB_VERSION}'
{_HEADER}{_VS_DECL}context Patient
define "CountLow": Count([Condition: "VS Low"])
define "CountMed": Count([Condition: "VS Med"])
define "CountHigh": Count([Condition: "VS High"])
""",
    "BenchCAP03": f"""library BenchCAP03 version '{LIB_VERSION}'
{_HEADER}{_VS_DECL}context Patient
define "WhereLow": Count([Condition] C where C.code in "VS Low")
define "WhereMed": Count([Condition] C where C.code in "VS Med")
define "WhereHigh": Count([Condition] C where C.code in "VS High")
""",
    "BenchCAP04": f"""library BenchCAP04 version '{LIB_VERSION}'
{_HEADER}{_VS_DECL}context Patient
define "ReturnLow": [Condition: "VS Low"] C return C.id.value
define "ReturnMed": [Condition: "VS Med"] C return C.id.value
define "ReturnHigh": [Condition: "VS High"] C return C.id.value
""",
    "BenchCAP05": f"""library BenchCAP05 version '{LIB_VERSION}'
{_HEADER}{_VS_DECL}context Patient
define "BaseMed": [Condition: "VS Med"]
define "TupleFromBase":
  Count("BaseMed" C return {{ id: Coalesce(C.id, ''), code: Coalesce(C.code.coding[0].code, '') }})
""",
    "BenchCAP06": f"""library BenchCAP06 version '{LIB_VERSION}'
{_HEADER}context Patient
define "WithJoin":
  Count([Condition] C
    with [Observation] O
      such that O.subject.reference.value = {_PATIENT_REF}
        and O.status.value = 'final'
        and O.code.coding[0].code = C.code.coding[0].code)
""",
    "BenchCAP07": f"""library BenchCAP07 version '{LIB_VERSION}'
{_HEADER}context Patient
define "WithoutJoin":
  Count([Condition] C
    without [Observation] O
      such that O.subject.reference.value = {_PATIENT_REF}
        and O.status.value = 'cancelled'
        and O.code.coding[0].code = C.code.coding[0].code)
""",
    "BenchCAP08": f"""library BenchCAP08 version '{LIB_VERSION}'
{_HEADER}{_VS_DECL}context Patient
define "SortedMed": [Condition: "VS Med"] C sort by id.value
""",
    "BenchCAP09": f"""library BenchCAP09 version '{LIB_VERSION}'
{_HEADER}{_VS_DECL}context Patient
define function "ComplexMatch"(C Condition):
  C.recordedDate is not null
    and StartsWith(ToString(C.recordedDate), '2024')
    and exists(C.clinicalStatus.coding CS where CS.code = 'active')
    and Length(Coalesce(C.id, '')) > 5
    and C.code in "VS High"
define "CompoundCount": Count([Condition] C where "ComplexMatch"(C))
""",
    "BenchCAP10": f"""library BenchCAP10 version '{LIB_VERSION}'
{_HEADER}{_VS_DECL}context Patient
define "ExistsHigh": exists([Condition: "VS High"])
""",
    "BenchCAP11": f"""library BenchCAP11 version '{LIB_VERSION}'
{_HEADER}context Patient
define "LetNonNullId":
  Count([Condition] C let CId: C.id where CId is not null)
""",
}


def library_resources() -> list[dict]:
    """FHIR Library resources (base64 CQL content) for engine preload."""
    out = []
    for lib_id, cql in LIBRARIES.items():
        out.append({
            "resourceType": "Library",
            "id": lib_id,
            "url": f"http://cqf-bench/fhir/Library/{lib_id}",
            "version": LIB_VERSION,
            # CQF Ruler resolves a library's CQL source by matching Library.name to
            # the `library <name>` identifier in the CQL — must be set or it can't load.
            "name": lib_id,
            "status": "active",
            "type": {"coding": [{
                "system": "http://terminology.hl7.org/CodeSystem/library-type",
                "code": "logic-library",
            }]},
            "content": [{
                "contentType": "text/cql",
                "data": base64.b64encode(cql.encode("utf-8")).decode("ascii"),
            }],
        })
    return out


def edge_lines() -> str:
    """Inline-only edge slot (CAP11): one Condition with no id, one with no code.
    Uses the corpus PID sentinel so it is stamped per patient at execute time."""
    no_id = {
        "resourceType": "Condition",
        "subject": {"reference": f"Patient/{C.PID}"},
        "code": {"coding": [{"system": C.SNOMED, "code": _HYP}]},
    }
    null_code = {
        "resourceType": "Condition",
        "id": f"cond-{C.PID}-edgenc",
        "subject": {"reference": f"Patient/{C.PID}"},
    }
    return "".join(json.dumps(r, separators=(",", ":")) + "\n" for r in (no_id, null_code))


def archetype_expected(spec: C.CorpusSpec) -> dict[str, dict[str, object]]:
    """Per-archetype value of every named metric, exact from the corpus rules."""
    out: dict[str, dict[str, object]] = {}
    D = spec.density
    for name, live in C.ARCHETYPES.items():
        e = C.build_archetype(spec, live).expected
        # Effective code per rank for this archetype (non-live bands -> OUT code).
        # The with/without joins match on code, so their counts depend on which
        # codes appear among the final (r<0.5D) vs cancelled (r>=0.5D) observations.
        eff = [C.BAND_CODES[(b if (b := C.band_for(r, D)) in live else "OUT")][0] for r in range(D)]
        final_codes = {eff[r] for r in range(D) if r < 0.5 * D}
        cancelled_codes = {eff[r] for r in range(D) if r >= 0.5 * D}
        semijoin = sum(1 for r in range(D) if eff[r] in final_codes)        # CAP06
        antijoin = sum(1 for r in range(D) if eff[r] not in cancelled_codes)  # CAP07
        out[name] = {
            "count_all": D,
            "vs_low": e["vs_low"],
            "vs_med": e["vs_med"],
            "vs_high": e["vs_high"],
            "semijoin": semijoin,
            "antijoin": antijoin,
            "compound": e["compound"],
            "exists_high": e["vs_high"] > 0,
            "let_nonnull": D,            # resident: every condition has an id
            "let_nonnull_inline": D + 1,  # inline adds edge slot (null-code has an id; null-id does not)
        }
    return out


# Scenario catalog: (family, library, expression, metric, result_type, [bands]).
# Each becomes {-P, -I} scenarios except CAP11 (-I only).
_FAMILIES = [
    ("CAP01", "BenchCAP01", {"": "CountAll"}, "count_all", "count", "PI"),
    ("CAP02", "BenchCAP02", {"L": "CountLow", "M": "CountMed", "H": "CountHigh"}, None, "count", "PI"),
    ("CAP03", "BenchCAP03", {"L": "WhereLow", "M": "WhereMed", "H": "WhereHigh"}, None, "count", "PI"),
    ("CAP04", "BenchCAP04", {"L": "ReturnLow", "M": "ReturnMed", "H": "ReturnHigh"}, None, "list", "PI"),
    ("CAP05", "BenchCAP05", {"": "TupleFromBase"}, "vs_med", "count", "PI"),
    ("CAP06", "BenchCAP06", {"": "WithJoin"}, "semijoin", "count", "PI"),
    ("CAP07", "BenchCAP07", {"": "WithoutJoin"}, "antijoin", "count", "PI"),
    ("CAP08", "BenchCAP08", {"": "SortedMed"}, "vs_med", "list", "PI"),
    ("CAP09", "BenchCAP09", {"": "CompoundCount"}, "compound", "count", "PI"),
    ("CAP10", "BenchCAP10", {"": "ExistsHigh"}, "exists_high", "boolean", "PI"),
    ("CAP11", "BenchCAP11", {"": "LetNonNullId"}, "let_nonnull", "count", "I"),
]

# band -> metric for the banded families
_BAND_METRIC = {"L": "vs_low", "M": "vs_med", "H": "vs_high"}


def write_catalog(out: Path, spec: C.CorpusSpec) -> dict:
    """Emit valuesets/, libraries/, expected/, inline-data/ and return manifest
    additions (the scenario list + artifact paths)."""
    for sub in ("valuesets", "libraries", "expected", "inline-data"):
        (out / sub).mkdir(parents=True, exist_ok=True)

    vsets = valueset_resources()
    libs = library_resources()
    for vs in vsets:
        (out / "valuesets" / f"{vs['id']}.json").write_text(json.dumps(vs, indent=2) + "\n")
    for lib in libs:
        (out / "libraries" / f"{lib['id']}.json").write_text(json.dumps(lib, indent=2) + "\n")

    # Per-archetype inline data templates (PID-tokenized): plain = the patient's
    # resident slice; -edge = slice + inline-only edge slot (for CAP11).
    for name, live in C.ARCHETYPES.items():
        block = C.build_archetype(spec, live).block
        (out / "inline-data" / f"{name}.ndjson").write_text(block)
        (out / "inline-data" / f"{name}-edge.ndjson").write_text(block + edge_lines())

    exp = archetype_expected(spec)
    scen = scenarios()
    for s in scen:
        doc = {
            "scenario": s["id"],
            "family": s["family"],
            "band": s["band"],
            "delivery": s["delivery"],
            "library": s["library"],
            "library_version": s["library_version"],
            "expression": s["expression"],
            "result_type": s["result_type"],
            "patient_selector": s["patient_selector"],
            "inline_include_edge": s["inline_include_edge"],
            "expected_by_archetype": {a: exp[a][s["metric"]] for a in C.ARCHETYPES},
        }
        (out / "expected" / f"{s['id']}.yaml").write_text(yaml.safe_dump(doc, sort_keys=False))

    return {
        "scenarios": scen,
        "valuesets": [f"valuesets/{vs['id']}.json" for vs in vsets],
        "libraries": [f"libraries/{lib['id']}.json" for lib in libs],
        "expected_dir": "expected",
        "inline_data_dir": "inline-data",
    }


def scenarios() -> list[dict]:
    """Expand the families into the full ~35 scenario list (metadata only)."""
    out: list[dict] = []
    for family, lib, exprs, metric, result_type, deliveries in _FAMILIES:
        for band, expr in exprs.items():
            m = metric or _BAND_METRIC[band]
            for delivery in deliveries:
                sid = f"{family}{('-' + band) if band else ''}-{delivery}"
                use_metric = "let_nonnull_inline" if (m == "let_nonnull" and delivery == "I") else m
                out.append({
                    "id": sid,
                    "family": family,
                    "band": band or None,
                    "delivery": delivery,         # P (resident) or I (inline)
                    "library": lib,
                    "library_version": LIB_VERSION,
                    "expression": expr,
                    "metric": use_metric,
                    "result_type": result_type,
                    "patient_selector": "all",
                    # CAP11 inline body carries the edge slot (null-id condition);
                    # all other inline bodies are exactly the patient's resident slice.
                    "inline_include_edge": family == "CAP11",
                })
    return out
