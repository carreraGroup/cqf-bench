#!/usr/bin/env python3
"""Prototype: corpus-as-spec generation.

Validates the generation design in docs/DESIGN_CORPUS_AND_TESTS.md:

  * Build ONE patient template (the deterministic substrate) once.
  * Materialize N patients by streaming a cheap per-patient *stamp*
    (string substitution), never holding the corpus in memory.
  * Optional selectivity-invariant *variation* so bytes differ per patient
    while expected counts stay exact.
  * Measure: spec size, stamp throughput, raw size, compressed size/ratio.

This is a throughput/sizing probe, NOT the production generator. No deps
beyond the stdlib (zstandard is used if importable, else gzip).
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import io
import json
import os
import time

try:
    import zstandard as _zstd  # type: ignore
except Exception:  # noqa: BLE001
    _zstd = None

PID = "__PID__"          # patient-id sentinel
MM = "__MM__"            # month sentinel (variation)
DD = "__DD__"            # day sentinel (variation)
NONCE = "__NONCE__"      # value nonce sentinel (variation)

SNOMED = "http://snomed.info/sct"
CLIN = "http://terminology.hl7.org/CodeSystem/condition-clinical"
BAND_CODES = {
    "L": ("38341003", "Hypertension"),
    "M": ("73211009", "Diabetes"),
    "H": ("195967001", "Asthma"),
    "OUT": ("90000001", "NonMatching"),
}


def band_for(r: int, D: int) -> str:
    if r < 0.2 * D:
        return "L"
    if r < 0.5 * D:
        return "M"
    if r < 0.8 * D:
        return "H"
    return "OUT"


# Patient archetypes (patient-level / population axis). Each archetype keeps only
# the listed resource bands "live"; the rest are downgraded to OUT codes. This
# gates *which cohorts a patient qualifies for*, mirroring the resource-band
# nesting one level up:
#   pL  qualifies cohort Low/Med/High   pM qualifies Med/High
#   pH  qualifies High only             pOUT qualifies none (non-qualifier)
ARCHETYPES = {
    "pL": {"L", "M", "H"},
    "pM": {"M", "H"},
    "pH": {"H"},
    "pOUT": set(),
}


def archetype_for(frac: float, thresholds: tuple[float, float, float]) -> str:
    t1, t2, t3 = thresholds
    if frac < t1:
        return "pL"
    if frac < t2:
        return "pM"
    if frac < t3:
        return "pH"
    return "pOUT"


def coprime_mult(D: int) -> int:
    """A fixed multiplier coprime to D for the independent rank permutation."""
    from math import gcd

    for a in (37, 41, 43, 47, 53, 59, 61, 67, 71, 73, 79, 83, 89, 97, 101):
        if gcd(a, D) == 1:
            return a
    a = D - 1
    while gcd(a, D) != 1 and a > 1:
        a -= 1
    return a


def build_template(D: int, live_bands: set[str]) -> tuple[str, dict]:
    """Build one archetype's NDJSON block with sentinels, plus expected counts.

    ``live_bands`` selects the patient archetype: a condition whose natural
    resource band is not live is downgraded to an OUT code (so the patient does
    not qualify for that cohort and the resource does not match that VS).
    """
    a = coprime_mult(D)
    lines: list[str] = []

    # Patient
    lines.append(json.dumps({"resourceType": "Patient", "id": PID}, separators=(",", ":")))

    exp = {
        "conditions_total": D,
        "vs_low": 0, "vs_med": 0, "vs_high": 0,
        "active": 0, "semijoin_final": 0, "compound": 0,
    }

    for r in range(D):
        r2 = (a * r) % D
        nb = band_for(r, D)
        b = nb if nb in live_bands else "OUT"
        code, disp = BAND_CODES[b]
        active = r < 0.5 * D
        recent = r2 < 0.3 * D
        year = "2024" if recent else "2010"
        obs_final = r < 0.5 * D

        # selectivity bookkeeping (exact, structural)
        if b in ("L", "M", "H"):
            exp["vs_high"] += 1
        if b in ("L", "M"):
            exp["vs_med"] += 1
        if b == "L":
            exp["vs_low"] += 1
        if active:
            exp["active"] += 1
        if obs_final:
            exp["semijoin_final"] += 1
        # CAP09 compound: code in VS_High (b in LMH) AND 2024 AND active AND len(id)>5
        if b in ("L", "M", "H") and recent and active:
            exp["compound"] += 1

        cond = {
            "resourceType": "Condition",
            "id": f"cond-{PID}-{r}",
            "subject": {"reference": f"Patient/{PID}"},
            "recordedDate": f"{year}-{MM}-{DD}T00:00:00Z",
            "clinicalStatus": {"coding": [{"system": CLIN, "code": "active" if active else "inactive"}]},
            "code": {"coding": [{"system": SNOMED, "code": code, "display": disp}]},
        }
        obs = {
            "resourceType": "Observation",
            "id": f"obs-{PID}-{r}",
            "status": "final" if obs_final else "cancelled",
            "subject": {"reference": f"Patient/{PID}"},
            "code": {"coding": [{"system": SNOMED, "code": code}]},
            "valueString": f"v-{NONCE}",
        }
        lines.append(json.dumps(cond, separators=(",", ":")))
        lines.append(json.dumps(obs, separators=(",", ":")))

    # edge slot (inline-only in production; included here for sizing)
    lines.append(json.dumps(
        {"resourceType": "Condition", "subject": {"reference": f"Patient/{PID}"},
         "code": {"coding": [{"system": SNOMED, "code": BAND_CODES['L'][0]}]}},
        separators=(",", ":")))  # no id
    exp["independent_mult"] = a
    return "\n".join(lines) + "\n", exp


def stamp(block: str, pid: str, variation: bool) -> str:
    out = block.replace(PID, pid)
    if variation:
        h = hashlib.blake2b(pid.encode(), digest_size=4).digest()
        mm = f"{(h[0] % 12) + 1:02d}"
        dd = f"{(h[1] % 28) + 1:02d}"
        nonce = h.hex()
        out = out.replace(MM, mm).replace(DD, dd).replace(NONCE, nonce)
    return out


def count_in_patient(text: str, D: int) -> dict:
    """Re-derive selectivity counts from a materialized patient (invariance check)."""
    a = coprime_mult(D)
    vs_low = vs_med = vs_high = active = 0
    for line in text.splitlines():
        if '"resourceType":"Condition"' not in line or '"id":"cond-' not in line:
            continue
        obj = json.loads(line)
        code = obj["code"]["coding"][0]["code"]
        if code in (BAND_CODES["L"][0], BAND_CODES["M"][0], BAND_CODES["H"][0]):
            vs_high += 1
        if code in (BAND_CODES["L"][0], BAND_CODES["M"][0]):
            vs_med += 1
        if code == BAND_CODES["L"][0]:
            vs_low += 1
        if obj["clinicalStatus"]["coding"][0]["code"] == "active":
            active += 1
    return {"vs_low": vs_low, "vs_med": vs_med, "vs_high": vs_high, "active": active}


def fmt_bytes(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024:
            return f"{n:.1f}{unit}"
        n /= 1024
    return f"{n:.1f}PB"


def materialize(blocks: dict, n: int, variation: bool, sink,
                thresholds: tuple[float, float, float]) -> tuple[float, int]:
    """Stamp n patients into sink, choosing each patient's archetype by rank.

    Returns (seconds, raw_bytes).
    """
    raw = 0
    inv_n = 1.0 / n
    t0 = time.perf_counter()
    for i in range(1, n + 1):
        block = blocks[archetype_for((i - 1) * inv_n, thresholds)]
        s = stamp(block, f"p{i}", variation)
        b = s.encode()
        raw += len(b)
        sink.write(b)
    return time.perf_counter() - t0, raw


def population_breakdown(n: int, thresholds: tuple[float, float, float]) -> dict:
    """Count archetypes and cohort qualifiers (cheap, no string ops)."""
    counts = {"pL": 0, "pM": 0, "pH": 0, "pOUT": 0}
    inv_n = 1.0 / n
    for i in range(n):
        counts[archetype_for(i * inv_n, thresholds)] += 1
    return {
        "archetypes": counts,
        "cohort_low": counts["pL"],                                  # qualifies VS_Low
        "cohort_med": counts["pL"] + counts["pM"],                   # qualifies VS_Med
        "cohort_high": counts["pL"] + counts["pM"] + counts["pH"],   # qualifies VS_High
        "non_qualifiers": counts["pOUT"],
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--density", type=int, default=100)
    ap.add_argument("--scales", type=int, nargs="+", default=[1000, 10000, 100000])
    ap.add_argument("--compress-scale", type=int, default=10000)
    ap.add_argument("--variation", action="store_true", default=True)
    ap.add_argument("--no-variation", dest="variation", action="store_false")
    ap.add_argument("--pop-thresholds", type=float, nargs=3, default=[0.2, 0.5, 0.8],
                    metavar=("T1", "T2", "T3"),
                    help="patient archetype cut points (pL<T1<=pM<T2<=pH<T3<=pOUT)")
    args = ap.parse_args()
    D = args.density
    thresholds = tuple(args.pop_thresholds)

    print(f"== Corpus-as-spec generation prototype (density D={D}, variation={args.variation}) ==\n")

    t0 = time.perf_counter()
    blocks = {name: build_template(D, live)[0] for name, live in ARCHETYPES.items()}
    exps = {name: build_template(D, live)[1] for name, live in ARCHETYPES.items()}
    build_ms = (time.perf_counter() - t0) * 1000
    block = blocks["pL"]
    exp = exps["pL"]
    spec_bytes = sum(len(b.encode()) for b in blocks.values())
    res_per_patient = block.count("\n")

    print("--- 1. Build archetype templates (once) ---")
    print(f"  build time            : {build_ms:.2f} ms  ({len(blocks)} archetypes)")
    print(f"  total spec on disk    : {fmt_bytes(spec_bytes)}  ({res_per_patient} resources/patient)")
    print(f"  independent mult a    : {exp['independent_mult']}  (r2 = a*r mod D)")
    print("  per-patient expected (resource-level), by archetype:")
    print(f"    {'archetype':>9} | {'VS_Low':>6} | {'VS_Med':>6} | {'VS_High':>7} | qualifies")
    quals = {"pL": "Low/Med/High", "pM": "Med/High", "pH": "High", "pOUT": "none"}
    for name in ("pL", "pM", "pH", "pOUT"):
        e = exps[name]
        print(f"    {name:>9} | {e['vs_low']:>6} | {e['vs_med']:>6} | {e['vs_high']:>7} | {quals[name]}")
    print()

    print("--- 2. Materialize throughput (stamp -> /dev/null) ---")
    print(f"  {'scale':>8} | {'time':>9} | {'patients/s':>11} | {'raw size':>10} | {'throughput':>11}")
    devnull = open(os.devnull, "wb")
    last = {}
    for n in args.scales:
        secs, raw = materialize(blocks, n, args.variation, devnull, thresholds)
        pps = n / secs
        mbps = raw / secs / (1024 * 1024)
        print(f"  {n:>8} | {secs:>8.3f}s | {pps:>11,.0f} | {fmt_bytes(raw):>10} | {mbps:>8.0f}MB/s")
        last = {"n": n, "secs": secs, "raw": raw, "pps": pps}
    devnull.close()
    print()

    # extrapolate to 100k from the largest run
    if last:
        for target in (100_000,):
            est_secs = target / last["pps"]
            est_raw = last["raw"] / last["n"] * target
            print(f"  extrapolated {target:,} patients: ~{est_secs:.1f}s, raw ~{fmt_bytes(est_raw)}")
    print()

    print("--- 3. Compression (materialized NDJSON) ---")
    cn = min(args.compress_scale, max(args.scales))
    # raw size for cn
    buf = io.BytesIO()
    materialize(blocks, cn, args.variation, buf, thresholds)
    raw_cn = buf.tell()
    buf.seek(0)
    data = buf.read()

    tg = time.perf_counter()
    gz = gzip.compress(data, compresslevel=6)
    gz_secs = time.perf_counter() - tg
    print(f"  scale {cn}: raw {fmt_bytes(raw_cn)}")
    print(f"  gzip -6 : {fmt_bytes(len(gz))}  ratio {raw_cn/len(gz):.1f}x  ({gz_secs:.2f}s)")
    if _zstd is not None:
        tz = time.perf_counter()
        cctx = _zstd.ZstdCompressor(level=10)
        zz = cctx.compress(data)
        zz_secs = time.perf_counter() - tz
        print(f"  zstd -10: {fmt_bytes(len(zz))}  ratio {raw_cn/len(zz):.1f}x  ({zz_secs:.2f}s)")
    else:
        print("  zstd    : (zstandard not installed; gzip shown as floor)")
    print()

    print("--- 4. Population (patient-level) selectivity ---")
    pn = min(100000, max(args.scales))
    pb = population_breakdown(pn, thresholds)
    print(f"  over {pn:,} patients (archetypes {pb['archetypes']}):")
    print(f"    qualify VS_Low      : {pb['cohort_low']:>7,}  ({pb['cohort_low']/pn:.0%})")
    print(f"    qualify VS_Med      : {pb['cohort_med']:>7,}  ({pb['cohort_med']/pn:.0%})")
    print(f"    qualify VS_High     : {pb['cohort_high']:>7,}  ({pb['cohort_high']/pn:.0%})")
    print(f"    non-qualifiers      : {pb['non_qualifiers']:>7,}  ({pb['non_qualifiers']/pn:.0%})")
    print()

    print("--- 5. Variation invariance check (counts must be identical) ---")
    base = count_in_patient(stamp(block, "p1", args.variation), D)
    other = count_in_patient(stamp(block, "p99999", args.variation), D)
    p1 = stamp(block, "p1", args.variation)
    p2 = stamp(block, "p2", args.variation)
    same_counts = base == other
    diff_bytes = p1 != p2
    print(f"  counts p1 == p99999 : {same_counts}  {base}")
    print(f"  bytes  p1 != p2     : {diff_bytes}  (caching defeated)")
    print(f"  counts match design : {base['vs_low']==exp['vs_low'] and base['vs_high']==exp['vs_high']}")


if __name__ == "__main__":
    main()
