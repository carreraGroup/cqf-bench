#!/usr/bin/env python
"""Independent correctness verifier for the generated corpus.

This does NOT trust the builder's own bookkeeping. It:
  1. materializes a corpus via the real generate path,
  2. parses the actual NDJSON bytes back,
  3. re-derives every expectation from the design rules independently, and
  4. classifies each patient's archetype from its *data* (which codes it carries),
     not from its index,
then asserts data == independent re-derivation == manifest.

Run: python -m unittest tests.test_corpus_generation
"""
from __future__ import annotations

import gzip
import json
import math
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from cqf_bench import corpus as C  # noqa: E402

try:
    import zstandard  # noqa: F401
    HAVE_ZSTD = True
except Exception:  # noqa: BLE001
    HAVE_ZSTD = False

HYP, DIA, AST, OUT = "38341003", "73211009", "195967001", "90000001"
VS_LOW, VS_MED, VS_HIGH = {HYP}, {HYP, DIA}, {HYP, DIA, AST}


def read_corpus(out: Path) -> list[str]:
    lines: list[str] = []
    manifest = json.loads((out / "manifest.json").read_text())
    for shard in manifest["shards"]:
        p = out / shard["file"]
        if p.suffix == ".gz":
            lines += gzip.open(p, "rt").read().splitlines()
        elif p.suffix == ".zst":
            import zstandard
            with open(p, "rb") as fh:
                lines += zstandard.ZstdDecompressor().stream_reader(fh).read().decode().splitlines()
        else:
            lines += p.read_text().splitlines()
    return lines


def independent_expected(D: int, live: set[str]) -> dict:
    """Re-derive per-patient expected counts straight from the design rules."""
    a = C.coprime_mult(D)
    assert math.gcd(a, D) == 1, "independent mult must be coprime to D"
    vs_low = vs_med = vs_high = active = recent = semijoin = compound = 0
    obs_final = obs_cancelled = 0
    for r in range(D):
        r2 = (a * r) % D
        nb = "L" if r < 0.2 * D else "M" if r < 0.5 * D else "H" if r < 0.8 * D else "OUT"
        b = nb if nb in live else "OUT"
        in_high = b in ("L", "M", "H")
        if in_high:
            vs_high += 1
        if b in ("L", "M"):
            vs_med += 1
        if b == "L":
            vs_low += 1
        is_active = r < 0.5 * D
        is_recent = r2 < 0.3 * D
        if is_active:
            active += 1
            obs_final += 1
            semijoin += 1          # has a final obs with matching code
        else:
            obs_cancelled += 1
        if is_recent:
            recent += 1
        if in_high and is_recent and is_active:
            compound += 1
    return dict(conditions=D, observations=D, vs_low=vs_low, vs_med=vs_med, vs_high=vs_high,
                active=active, recent=recent, semijoin=semijoin, compound=compound,
                obs_final=obs_final, obs_cancelled=obs_cancelled)


def classify_archetype(codes: set[str]) -> str:
    """Infer archetype purely from which catalog codes the patient carries."""
    if HYP in codes:
        return "pL"
    if DIA in codes:
        return "pM"
    if AST in codes:
        return "pH"
    return "pOUT"


def actual_counts(conds: list[dict], obs_by_rank: dict[str, dict]) -> dict:
    vs_low = vs_med = vs_high = active = recent = semijoin = compound = 0
    for c in conds:
        code = c["code"]["coding"][0]["code"]
        rank = c["id"].rsplit("-", 1)[1]
        date = c["recordedDate"]
        status = c["clinicalStatus"]["coding"][0]["code"]
        idlen = len(c["id"])
        if code in VS_HIGH:
            vs_high += 1
        if code in VS_MED:
            vs_med += 1
        if code in VS_LOW:
            vs_low += 1
        if status == "active":
            active += 1
        if date.startswith("2024"):
            recent += 1
        o = obs_by_rank.get(rank)
        if o is not None and o["status"] == "final" and o["code"]["coding"][0]["code"] == code:
            semijoin += 1
        if code in VS_HIGH and date.startswith("2024") and status == "active" and idlen > 5:
            compound += 1
    obs_final = sum(1 for o in obs_by_rank.values() if o["status"] == "final")
    obs_cancelled = sum(1 for o in obs_by_rank.values() if o["status"] == "cancelled")
    return dict(conditions=len(conds), observations=len(obs_by_rank), vs_low=vs_low, vs_med=vs_med,
                vs_high=vs_high, active=active, recent=recent, semijoin=semijoin, compound=compound,
                obs_final=obs_final, obs_cancelled=obs_cancelled)


def verify(out: Path, spec: C.CorpusSpec) -> dict:
    manifest = C.write_corpus(out, spec)
    lines = read_corpus(out)

    # structural: no sentinels, all valid JSON
    assert all("__" not in ln for ln in lines), "sentinel leak"
    resources = [json.loads(ln) for ln in lines]

    # group by patient
    patients: dict[str, dict] = {}
    for res in resources:
        rt = res["resourceType"]
        if rt == "Patient":
            patients.setdefault(res["id"], {"conds": [], "obs": {}})
        else:
            pid = res["subject"]["reference"].split("/", 1)[1]
            p = patients.setdefault(pid, {"conds": [], "obs": {}})
            rank = res["id"].rsplit("-", 1)[1]
            if rt == "Condition":
                p["conds"].append(res)
            elif rt == "Observation":
                p["obs"][rank] = res

    assert len(patients) == spec.scale, f"patient count {len(patients)} != {spec.scale}"

    # id uniqueness across whole corpus
    ids = [r["id"] for r in resources if "id" in r]
    assert len(ids) == len(set(ids)), "duplicate resource id"

    # referential integrity: every subject ref resolves to a present Patient
    for res in resources:
        if res["resourceType"] != "Patient":
            assert res["subject"]["reference"].split("/", 1)[1] in patients, "dangling subject ref"

    pop = {"pL": 0, "pM": 0, "pH": 0, "pOUT": 0}
    checked = 0
    for pid, p in patients.items():
        codes = {c["code"]["coding"][0]["code"] for c in p["conds"]}
        arch = classify_archetype(codes)
        pop[arch] += 1
        live = C.ARCHETYPES[arch]
        exp = independent_expected(spec.density, live)
        act = actual_counts(p["conds"], p["obs"])
        for k in exp:
            assert act[k] == exp[k], f"{pid} {arch} {k}: data={act[k]} expected={exp[k]}"
        checked += 1

    # population selectivity from DATA classification
    n = spec.scale
    t1, t2, t3 = spec.population_mix
    exp_pop = {"pL": round(t1 * n), "pM": round((t2 - t1) * n),
               "pH": round((t3 - t2) * n), "pOUT": round((1 - t3) * n)}
    assert pop == exp_pop, f"population {pop} != {exp_pop}"

    # cross-check manifest's own bookkeeping matches independent re-derivation
    for arch, live in C.ARCHETYPES.items():
        exp = independent_expected(spec.density, live)
        m = manifest["expected_resource_level_by_archetype"][arch]
        for k in ("vs_low", "vs_med", "vs_high", "compound"):
            assert m[k] == exp[k], f"manifest {arch} {k}: {m[k]} != {exp[k]}"

    return {"patients_checked": checked, "population": pop}


def _decompressed(out: Path) -> bytes:
    return "\n".join(read_corpus(out)).encode()


class TestCorpusGeneration(unittest.TestCase):
    CONFIGS = [
        ("default D=100 scale=1000", C.CorpusSpec(scale=1000, fmt="ndjson")),
        ("density D=50", C.CorpusSpec(scale=1000, density=50, fmt="ndjson")),
        ("custom mix 10/40/90", C.CorpusSpec(scale=1000, population_mix=(0.1, 0.4, 0.9), fmt="ndjson")),
        ("sharded scale=1000 shard=300", C.CorpusSpec(scale=1000, shard_size=300, fmt="ndjson")),
        ("no variation", C.CorpusSpec(scale=500, variation=False, fmt="ndjson")),
        ("gzip format", C.CorpusSpec(scale=400, fmt="ndjson-gz")),
        ("odd density D=37", C.CorpusSpec(scale=600, density=37, fmt="ndjson")),
    ]

    def test_configs(self):
        for name, spec in self.CONFIGS:
            with self.subTest(config=name), tempfile.TemporaryDirectory() as d:
                r = verify(Path(d), spec)
                self.assertEqual(sum(r["population"].values()), spec.scale)

    def test_reproducible(self):
        spec = C.CorpusSpec(scale=300, fmt="ndjson")
        with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
            ma = C.write_corpus(Path(a), C.CorpusSpec(**vars(spec)))
            mb = C.write_corpus(Path(b), C.CorpusSpec(**vars(spec)))
            self.assertEqual(ma["rules_hash"], mb["rules_hash"])
            self.assertEqual(_decompressed(Path(a)), _decompressed(Path(b)))

    def test_variation_changes_bytes_not_counts(self):
        # variation on: per-patient bytes differ; per-patient counts identical (verified in test_configs).
        with tempfile.TemporaryDirectory() as d:
            C.write_corpus(Path(d), C.CorpusSpec(scale=10, fmt="ndjson", variation=True))
            lines = read_corpus(Path(d))
            p1 = [l for l in lines if "-p1-" in l or '"p1"' in l]
            p2 = [l for l in lines if "-p2-" in l or '"p2"' in l]
            # same archetype (both pL at scale 10), but the value nonce/date differ
            self.assertNotEqual(p1, [l.replace("-p2-", "-p1-").replace('"p2"', '"p1"') for l in p2])

    @unittest.skipUnless(HAVE_ZSTD, "zstandard not installed")
    def test_zstd_path(self):
        with tempfile.TemporaryDirectory() as d:
            spec = C.CorpusSpec(scale=500, fmt="ndjson-zst")
            manifest = verify(Path(d), spec)  # full correctness over the zst round-trip
            self.assertEqual(manifest["population"]["pL"], 100)
            # confirm it actually used zstd (no silent gzip fallback)
            self.assertEqual(spec.fmt, "ndjson-zst")
            self.assertTrue(any(s["file"].endswith(".zst")
                                for s in json.loads((Path(d) / "manifest.json").read_text())["shards"]))


class TestCatalog(unittest.TestCase):
    def test_catalog_emits_and_expected(self):
        import base64
        import yaml
        from cqf_bench import catalog

        spec = C.CorpusSpec(scale=200, fmt="ndjson")
        with tempfile.TemporaryDirectory() as d:
            out = Path(d)
            C.write_corpus(out, spec)
            cat = catalog.write_catalog(out, spec)

            self.assertEqual(len(cat["scenarios"]), 33)
            self.assertEqual(len(cat["libraries"]), 11)
            self.assertEqual(len(cat["valuesets"]), 3)

            # every library decodes to non-empty CQL
            for lib in cat["libraries"]:
                obj = json.loads((out / lib).read_text())
                cql = base64.b64decode(obj["content"][0]["data"]).decode()
                self.assertIn("library Bench", cql)

            # exact expected values match the corpus design
            exp = catalog.archetype_expected(spec)
            self.assertEqual(exp["pL"]["vs_low"], 20)
            self.assertEqual(exp["pL"]["vs_high"], 80)
            self.assertEqual(exp["pM"]["vs_high"], 60)
            self.assertEqual(exp["pL"]["compound"], 16)
            self.assertEqual(exp["pOUT"]["exists_high"], False)

            # every scenario has an expected file covering all four archetypes
            for s in cat["scenarios"]:
                doc = yaml.safe_load((out / "expected" / f"{s['id']}.yaml").read_text())
                self.assertEqual(set(doc["expected_by_archetype"]), set(C.ARCHETYPES))

            # inline edge slot only on CAP11; -edge template adds exactly 2 resources
            edge_families = {s["family"] for s in cat["scenarios"] if s["inline_include_edge"]}
            self.assertEqual(edge_families, {"CAP11"})
            plain = (out / "inline-data" / "pL.ndjson").read_text().count("\n")
            edged = (out / "inline-data" / "pL-edge.ndjson").read_text().count("\n")
            self.assertEqual(edged - plain, 2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
