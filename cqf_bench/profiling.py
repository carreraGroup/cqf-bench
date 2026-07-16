"""Pool profiler — the statistical fingerprint + selectivity spectrum.

Reads a compact Synthea pool (:mod:`cqf_bench.synthea`) and produces:
  * a **fingerprint** (resource mix, demographics, temporal span, per-type code frequency
    with **patient-level prevalence** and skew, and numeric Observation value distributions),
  * a small **Parquet stats sidecar** (the analytics substrate).

Two uses: (a) document the corpus in the spec, and (b) serve as the fidelity oracle to
validate that an expanded corpus is still statistically the pool (resource mix scales K×,
prevalence fractions invariant). The "selectivity spectrum" — patient-level prevalence per
code — is the thing Blaze curates by hand; here it is measured.
"""
from __future__ import annotations

import collections
import json
import statistics
from pathlib import Path

from .synthea import iter_pool_patients

CODED_TYPES = {
    "Condition": ["code"],
    "Observation": ["code"],
    "Procedure": ["code"],
    "Encounter": ["type"],
    "MedicationRequest": ["medicationCodeableConcept"],
    "Immunization": ["vaccineCode"],
    "DiagnosticReport": ["code"],
    "AllergyIntolerance": ["code"],
}
_DATE_FIELDS = ("effectiveDateTime", "recordedDate", "onsetDateTime", "issued", "authoredOn")


def _codings(res: dict, fields: list[str]) -> list[tuple[str, str, str]]:
    out = []
    for field in fields:
        cc = res.get(field)
        if isinstance(cc, dict):
            for c in cc.get("coding", []) or []:
                out.append((c.get("system", ""), str(c.get("code", "")), c.get("display", "")))
    return out


def _quantiles(values: list[float], qs=(0, 0.5, 0.9, 0.95, 0.99, 1.0)) -> dict:
    if not values:
        return {}
    s = sorted(values)
    return {str(q): round(s[min(len(s) - 1, int(round(q * (len(s) - 1))))], 3) for q in qs}


def _gini(counts: list[int]) -> float:
    """Skew of a frequency distribution (0 = uniform, →1 = a few codes dominate)."""
    if not counts:
        return 0.0
    s = sorted(counts)
    n, total = len(s), sum(s)
    if total == 0:
        return 0.0
    cum = sum(i * x for i, x in enumerate(s, start=1))
    return round((2 * cum) / (n * total) - (n + 1) / n, 4)


def profile(pool_dir: Path, manifest: dict, top: int = 25) -> dict:
    type_counts: collections.Counter = collections.Counter()
    per_patient_resources: list[int] = []
    gender: collections.Counter = collections.Counter()
    ages: list[int] = []
    code_res: dict = collections.defaultdict(collections.Counter)   # rtype -> (sys,code) -> #resources
    code_pat: dict = collections.defaultdict(collections.Counter)   # rtype -> (sys,code) -> #patients
    display: dict = {}
    obs_numeric: dict = collections.defaultdict(list)
    obs_unit: dict = {}
    years: list[int] = []
    n_patients = 0

    for lines in iter_pool_patients(pool_dir, manifest):
        n_patients += 1
        seen: dict = collections.defaultdict(set)
        count = 0
        for ln in lines:
            res = json.loads(ln)
            rtype = res.get("resourceType")
            if not rtype:
                continue
            count += 1
            type_counts[rtype] += 1
            if rtype == "Patient":
                gender[res.get("gender", "unknown")] += 1
                b = res.get("birthDate", "")
                if len(b) >= 4 and b[:4].isdigit():
                    ages.append(2026 - int(b[:4]))
            if rtype in CODED_TYPES:
                for sys, code, disp in _codings(res, CODED_TYPES[rtype]):
                    key = (sys, code)
                    code_res[rtype][key] += 1
                    seen[rtype].add(key)
                    if disp and key not in display:
                        display[key] = disp
            if rtype == "Observation":
                vq = res.get("valueQuantity")
                if isinstance(vq, dict) and isinstance(vq.get("value"), (int, float)):
                    for sys, code, _d in _codings(res, ["code"]):
                        obs_numeric[(sys, code)].append(float(vq["value"]))
                        obs_unit.setdefault((sys, code), vq.get("unit", ""))
            for f in _DATE_FIELDS:
                v = res.get(f)
                if isinstance(v, str) and len(v) >= 4 and v[:4].isdigit():
                    years.append(int(v[:4]))
        per_patient_resources.append(count)
        for rtype, keys in seen.items():
            for key in keys:
                code_pat[rtype][key] += 1

    def code_table(rtype: str) -> list[dict]:
        rows = []
        for key, rcount in code_res[rtype].most_common(top):
            pcount = code_pat[rtype].get(key, 0)
            rows.append({
                "system": key[0].replace("http://", "").replace("https://", ""),
                "code": key[1], "display": display.get(key, "")[:48],
                "resources": rcount, "patients": pcount,
                "patient_pct": round(100 * pcount / n_patients, 2) if n_patients else 0,
            })
        return rows

    coded = {
        rtype: {"distinct_codes": len(code_res[rtype]),
                "skew_gini": _gini(list(code_res[rtype].values())),
                "top": code_table(rtype)}
        for rtype in CODED_TYPES if rtype in code_res
    }
    obs_values = [
        {"code": k[1], "display": display.get(k, "")[:40], "unit": obs_unit.get(k, ""),
         "n": len(v), "quantiles": _quantiles(v)}
        for k, v in sorted(obs_numeric.items(), key=lambda kv: len(kv[1]), reverse=True)[:12]
    ]
    ppr = per_patient_resources or [0]
    return {
        "pool_sha256": manifest.get("pool_sha256"),
        "totals": {
            "patients": n_patients,
            "resources": sum(type_counts.values()),
            "resources_per_patient": {
                "min": min(ppr), "median": round(statistics.median(ppr), 1),
                "mean": round(statistics.mean(ppr), 1),
                "p95": sorted(ppr)[min(len(ppr) - 1, int(0.95 * (len(ppr) - 1)))],
                "max": max(ppr),
            },
            "resource_types": dict(type_counts.most_common()),
        },
        "demographics": {
            "gender": dict(gender),
            "age_quantiles": _quantiles([float(a) for a in ages]) if ages else {},
        },
        "temporal": {"min_year": min(years) if years else None,
                     "max_year": max(years) if years else None},
        "coded_resources": coded,
        "observation_values": obs_values,
    }


def render_md(fp: dict) -> str:
    t = fp["totals"]
    L = ["# Synthea Pool Fingerprint\n",
         f"- **{t['patients']:,} patients**, **{t['resources']:,} resources**, "
         f"{t['resources_per_patient']['mean']} res/patient "
         f"(median {t['resources_per_patient']['median']}, max {t['resources_per_patient']['max']})",
         f"- Gender {fp['demographics']['gender']}; age q {fp['demographics'].get('age_quantiles', {})}",
         f"- Temporal span {fp['temporal']['min_year']}–{fp['temporal']['max_year']}\n",
         "## Selectivity spectrum (patient-level prevalence)\n"]
    for rtype, prof in fp["coded_resources"].items():
        L.append(f"### {rtype} — {prof['distinct_codes']} codes, skew(gini)={prof['skew_gini']}")
        L.append("| code | display | patients % | # res |")
        L.append("|---|---|---:|---:|")
        for r in prof["top"][:10]:
            L.append(f"| {r['code']} | {r['display']} | {r['patient_pct']}% | {r['resources']:,} |")
        L.append("")
    if fp["observation_values"]:
        L.append("## Observation numeric values (value-predicate selectivity)\n")
        L.append("| code | display | unit | n | p50 | p90 | p95 | p99 | max |")
        L.append("|---|---|---|---:|---:|---:|---:|---:|---:|")
        for o in fp["observation_values"]:
            q = o["quantiles"]
            L.append(f"| {o['code']} | {o['display']} | {o['unit']} | {o['n']:,} | "
                     f"{q.get('0.5','')} | {q.get('0.9','')} | {q.get('0.95','')} | "
                     f"{q.get('0.99','')} | {q.get('1.0','')} |")
        L.append("")
    return "\n".join(L)


def write_stats_sidecar(fp: dict, path: Path) -> bool:
    """Write the code-prevalence sidecar as Parquet (analytics substrate). No-op if
    pyarrow is unavailable. Returns True if written."""
    try:
        import pyarrow as pa
        import pyarrow.parquet as pq
    except Exception:  # noqa: BLE001
        return False
    rows = {"rtype": [], "system": [], "code": [], "display": [],
            "patients": [], "patient_pct": [], "resources": []}
    for rtype, prof in fp["coded_resources"].items():
        for r in prof["top"]:
            rows["rtype"].append(rtype)
            for k in ("system", "code", "display", "patients", "patient_pct", "resources"):
                rows[k].append(r[k])
    pq.write_table(pa.table(rows), path, compression="zstd", compression_level=19)
    return True
