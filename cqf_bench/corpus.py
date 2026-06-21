"""Corpus builder — the generation core.

Implements docs/DESIGN_CORPUS_AND_TESTS.md: one deterministic substrate built
from K patient archetypes (patient-level / population selectivity) over a fixed
per-patient resource mix (resource-level selectivity), materialized by a
streaming per-patient *stamp*.

Scope of this module: the scenario-agnostic resident substrate (the `data/`
NDJSON + manifest). Per-scenario `expected/` and `inline/` artifacts are
produced by the (separate) scenario-catalog step.
"""
from __future__ import annotations

import gzip
import hashlib
import json
from dataclasses import dataclass, field
from math import gcd
from pathlib import Path
from typing import Iterator

try:  # optional, better ratio + speed than gzip
    import zstandard as _zstd  # type: ignore
except Exception:  # noqa: BLE001
    _zstd = None

BUILDER_VERSION = "corpus-v1"

# ---- sentinels (stamped per patient) ----------------------------------------
PID = "__PID__"      # patient id
MM = "__MM__"        # month (variation)
DD = "__DD__"        # day (variation)
NONCE = "__NONCE__"  # value nonce (variation)

# ---- terminology ------------------------------------------------------------
SNOMED = "http://snomed.info/sct"
CLIN = "http://terminology.hl7.org/CodeSystem/condition-clinical"
BAND_CODES = {
    "L": ("38341003", "Hypertension"),
    "M": ("73211009", "Diabetes"),
    "H": ("195967001", "Asthma"),
    "OUT": ("90000001", "NonMatching"),
}

# Patient archetypes: which resource bands stay "live" (non-live -> OUT codes).
# Mirrors the nested VS structure one level up (population selectivity).
ARCHETYPES: dict[str, set[str]] = {
    "pL": {"L", "M", "H"},   # qualifies Low/Med/High
    "pM": {"M", "H"},        # qualifies Med/High
    "pH": {"H"},             # qualifies High only
    "pOUT": set(),           # qualifies none (non-qualifier)
}


def band_for(r: int, D: int) -> str:
    if r < 0.2 * D:
        return "L"
    if r < 0.5 * D:
        return "M"
    if r < 0.8 * D:
        return "H"
    return "OUT"


def coprime_mult(D: int) -> int:
    """Fixed multiplier coprime to D for the independent rank permutation r2."""
    for a in (37, 41, 43, 47, 53, 59, 61, 67, 71, 73, 79, 83, 89, 97, 101):
        if gcd(a, D) == 1:
            return a
    a = max(2, D - 1)
    while gcd(a, D) != 1 and a > 1:
        a -= 1
    return a


@dataclass
class CorpusSpec:
    scale: int
    density: int = 100
    # archetype cut points (pL < t1 <= pM < t2 <= pH < t3 <= pOUT), as fractions
    population_mix: tuple[float, float, float] = (0.2, 0.5, 0.8)
    variation: bool = True
    seed: int = 0
    shard_size: int = 50_000
    fmt: str = "ndjson-zst"  # ndjson | ndjson-gz | ndjson-zst

    def rules_hash(self) -> str:
        payload = json.dumps({
            "v": BUILDER_VERSION,
            "density": self.density,
            "mix": self.population_mix,
            "variation": self.variation,
            "seed": self.seed,
            "codes": BAND_CODES,
            "archetypes": {k: sorted(v) for k, v in ARCHETYPES.items()},
        }, sort_keys=True).encode()
        return hashlib.sha256(payload).hexdigest()[:16]


@dataclass
class ArchetypeBuild:
    block: str                      # NDJSON with sentinels (one patient)
    expected: dict = field(default_factory=dict)
    resources_per_patient: int = 0


def build_archetype(spec: CorpusSpec, live_bands: set[str]) -> ArchetypeBuild:
    """Build one archetype's per-patient NDJSON block (with sentinels)."""
    D = spec.density
    a = coprime_mult(D)
    lines: list[str] = [json.dumps({"resourceType": "Patient", "id": PID}, separators=(",", ":"))]
    exp = {"conditions_total": D, "vs_low": 0, "vs_med": 0, "vs_high": 0,
           "active": 0, "semijoin_final": 0, "compound": 0, "independent_mult": a}

    for r in range(D):
        r2 = (a * r) % D
        nb = band_for(r, D)
        b = nb if nb in live_bands else "OUT"
        code, disp = BAND_CODES[b]
        active = r < 0.5 * D
        recent = r2 < 0.3 * D
        year = "2024" if recent else "2010"
        obs_final = r < 0.5 * D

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
        if b in ("L", "M", "H") and recent and active:
            exp["compound"] += 1

        lines.append(json.dumps({
            "resourceType": "Condition",
            "id": f"cond-{PID}-{r}",
            "subject": {"reference": f"Patient/{PID}"},
            "recordedDate": f"{year}-{MM}-{DD}T00:00:00Z",
            "clinicalStatus": {"coding": [{"system": CLIN, "code": "active" if active else "inactive"}]},
            "code": {"coding": [{"system": SNOMED, "code": code, "display": disp}]},
        }, separators=(",", ":")))
        lines.append(json.dumps({
            "resourceType": "Observation",
            "id": f"obs-{PID}-{r}",
            "status": "final" if obs_final else "cancelled",
            "subject": {"reference": f"Patient/{PID}"},
            "code": {"coding": [{"system": SNOMED, "code": code}]},
            "valueString": f"v-{NONCE}",
        }, separators=(",", ":")))

    block = "\n".join(lines) + "\n"
    return ArchetypeBuild(block=block, expected=exp, resources_per_patient=block.count("\n"))


def archetype_for(frac: float, thresholds: tuple[float, float, float]) -> str:
    t1, t2, t3 = thresholds
    if frac < t1:
        return "pL"
    if frac < t2:
        return "pM"
    if frac < t3:
        return "pH"
    return "pOUT"


def _stamp(block: str, pid: str, variation: bool, seed: int) -> str:
    out = block.replace(PID, pid)
    if variation:
        h = hashlib.blake2b(f"{seed}:{pid}".encode(), digest_size=4).digest()
        out = (out.replace(MM, f"{(h[0] % 12) + 1:02d}")
                  .replace(DD, f"{(h[1] % 28) + 1:02d}")
                  .replace(NONCE, h.hex()))
    else:
        out = out.replace(MM, "06").replace(DD, "15").replace(NONCE, "x")
    return out


def population_breakdown(spec: CorpusSpec) -> dict:
    counts = {"pL": 0, "pM": 0, "pH": 0, "pOUT": 0}
    n = spec.scale
    inv = 1.0 / n
    for i in range(n):
        counts[archetype_for(i * inv, spec.population_mix)] += 1
    return {
        "archetypes": counts,
        "qualify_vs_low": counts["pL"],
        "qualify_vs_med": counts["pL"] + counts["pM"],
        "qualify_vs_high": counts["pL"] + counts["pM"] + counts["pH"],
        "non_qualifiers": counts["pOUT"],
    }


def iter_patients(spec: CorpusSpec, blocks: dict[str, str]) -> Iterator[bytes]:
    """Yield one NDJSON byte-chunk per patient (p1..pN), archetype by rank."""
    n = spec.scale
    inv = 1.0 / n
    for i in range(1, n + 1):
        block = blocks[archetype_for((i - 1) * inv, spec.population_mix)]
        yield _stamp(block, f"p{i}", spec.variation, spec.seed).encode()


# ---- compressed writers ------------------------------------------------------
def _ext(fmt: str) -> str:
    return {"ndjson": "ndjson", "ndjson-gz": "ndjson.gz", "ndjson-zst": "ndjson.zst"}[fmt]


def _open_writer(path: Path, fmt: str):
    if fmt == "ndjson":
        return open(path, "wb")
    if fmt == "ndjson-gz":
        return gzip.open(path, "wb", compresslevel=6)
    if fmt == "ndjson-zst":
        if _zstd is None:
            raise RuntimeError("ndjson-zst requested but the 'zstandard' package is not installed")
        return _zstd.ZstdCompressor(level=10).stream_writer(open(path, "wb"))
    raise ValueError(f"unknown format {fmt!r}")


def write_corpus(out: Path, spec: CorpusSpec, progress=None) -> dict:
    """Materialize the resident substrate + manifest. Returns the manifest dict.

    ``progress`` (optional) is called with the per-patient count as each patient
    is written, for a progress bar.
    """
    if spec.fmt == "ndjson-zst" and _zstd is None:
        spec.fmt = "ndjson-gz"  # graceful fallback
    data_dir = out / "data"
    data_dir.mkdir(parents=True, exist_ok=True)

    blocks = {name: build_archetype(spec, live).block for name, live in ARCHETYPES.items()}
    sample = build_archetype(spec, ARCHETYPES["pL"])

    shards: list[dict] = []
    raw_bytes = 0
    patients = iter_patients(spec, blocks)
    written = 0
    shard_idx = 0
    while written < spec.scale:
        take = min(spec.shard_size, spec.scale - written)
        name = f"patients-{shard_idx:04d}.{_ext(spec.fmt)}"
        path = data_dir / name
        w = _open_writer(path, spec.fmt)
        sub = 0
        try:
            for chunk in patients:
                w.write(chunk)
                raw_bytes += len(chunk)
                sub += 1
                if progress is not None:
                    progress(1)
                if sub >= take:
                    break
        finally:
            w.close()
        shards.append({"file": f"data/{name}", "patients": sub, "stored_bytes": path.stat().st_size})
        written += sub
        shard_idx += 1

    expected_by_arch = {name: build_archetype(spec, live).expected
                        for name, live in ARCHETYPES.items()}
    manifest = {
        "layout": BUILDER_VERSION,
        "rules_hash": spec.rules_hash(),
        "scale": spec.scale,
        "density": spec.density,
        "population_mix": list(spec.population_mix),
        "variation": spec.variation,
        "seed": spec.seed,
        "format": spec.fmt,
        "resources_per_patient": sample.resources_per_patient,
        "raw_bytes": raw_bytes,
        "stored_bytes": sum(s["stored_bytes"] for s in shards),
        "shards": shards,
        "population": population_breakdown(spec),
        "expected_resource_level_by_archetype": expected_by_arch,
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    return manifest
