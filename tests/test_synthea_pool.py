"""Phase A oracle: Synthea pool normalization + deterministic-tiling composability.

Fast unit tests build a tiny Synthea-like corpus in a tmp dir (so CI needs no Synthea
run), plus a guarded integration test against the committed `bench/pools/tiny` pool.

The central property under test — the reason the answer key survives scaling — is
``population_count(k · pool) == k · population_count(pool)`` with referential integrity
and id-uniqueness preserved across tiles.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from cqf_bench import answerkey, synthea
from cqf_bench.expander import expand_patient, iter_expanded_with_base

# mini_pool / answer_key / catalog_dir fixtures live in tests/conftest.py


def test_pool_is_a_single_compact_file(mini_pool):
    """A pool is never split: exactly one data file, named in the manifest, hashed as-is."""
    out, man = mini_pool
    assert "shards" not in man, "sharding was removed — the manifest must carry one `data` entry"
    data_files = sorted(p.name for p in (out / "data").iterdir())
    assert len(data_files) == 1, f"expected exactly one data file, found {data_files}"
    assert man["data"]["file"] == f"data/{data_files[0]}"
    assert (out / man["data"]["file"]).exists()
    # the pool hash is the hash of that one file — no hash-of-hashes indirection
    assert man["pool_sha256"] == synthea.sha256_file(out / man["data"]["file"])
    assert man["data"]["patients"] == man["scale"]
    assert man["data"]["stored_bytes"] == (out / man["data"]["file"]).stat().st_size


def test_expanded_corpus_is_a_single_compact_file(mini_pool, tmp_path):
    """Materializing a tiled corpus also yields exactly one file, at any scale."""
    from cqf_bench.expander import write_expanded_corpus

    out, man = mini_pool
    corpus = tmp_path / "corpus"
    cman = write_expanded_corpus(out, man, corpus, k_tiles=4, seed=0, fmt="ndjson")
    assert "shards" not in cman
    data_files = sorted(p.name for p in (corpus / "data").iterdir())
    assert len(data_files) == 1, f"expected exactly one data file, found {data_files}"
    assert cman["data"]["file"] == f"data/{data_files[0]}"
    assert cman["scale"] == 4 * man["scale"]
    assert cman["data"]["patients"] == cman["scale"]


def test_normalization_removes_urn_and_keeps_integrity(mini_pool):
    out, man = mini_pool
    assert man["scale"] == 3
    ids, refs = set(), []
    for lines in synthea.iter_pool_patients(out, man):
        assert '"resourceType":"Patient"' in lines[0]  # Patient first
        for ln in lines:
            r = json.loads(ln)
            ids.add(f"{r['resourceType']}/{r['id']}")

            def walk(n):
                if isinstance(n, dict):
                    for k, v in n.items():
                        if k == "reference":
                            refs.append(v)
                        else:
                            walk(v)
                elif isinstance(n, list):
                    for x in n:
                        walk(x)
            walk(r)
    assert not any(x.startswith("urn:uuid:") for x in refs), "urn:uuid refs not normalized"
    literal = [x for x in refs if "/" in x and not x.startswith(("urn:", "#", "http")) and "?" not in x]
    assert literal and all(x in ids for x in literal), "intra-patient refs must resolve"


def test_tally_expected_counts(mini_pool):
    out, man = mini_pool
    q = answerkey.tally(out, man)["queries"]
    assert q["Q01"]["population_count"] == 3          # pain: all
    assert q["Q02"]["population_count"] == 2          # gingivitis: pA, pC
    assert q["Q04"]["population_count"] == 1          # weight>100: pA only
    assert q["Q06"]["population_count"] == 2          # procedure→gingivitis: pA, pC


@pytest.mark.parametrize("K", [1, 2, 3, 5])
def test_expander_composes_and_preserves_integrity(mini_pool, K):
    out, man = mini_pool
    base = answerkey.tally(out, man)["queries"]
    queries = answerkey.seed_queries()
    pop = {qq.id: 0 for qq in queries}
    ids = set()
    n = 0
    for base_id, tile, resources in iter_expanded_with_base(out, man, K):
        n += 1
        owned = set()
        for r in resources:
            key = f"{r['resourceType']}/{r['id']}"
            assert key not in ids, f"id collision {key} at tile {tile}"
            ids.add(key)
            owned.add(key)
        # referential integrity within the (re-id'd) patient
        for r in resources:
            for ref in _iter_refs(r):
                if "/" in ref and not ref.startswith(("urn:", "#", "http")) and "?" not in ref:
                    assert ref in owned, f"dangling {ref} at tile {tile}"
        for qq in queries:
            v = qq.fn(resources)
            # per-tile invariance: value equals the base pool patient's value
            assert v == base[qq.id]["per_patient"][base_id]
            if answerkey._qualifies(qq.result_type, v):
                pop[qq.id] += 1
    assert n == K * man["scale"]
    for qq in queries:
        assert pop[qq.id] == K * base[qq.id]["population_count"], qq.id


def test_tile0_is_identity(mini_pool):
    out, man = mini_pool
    lines = next(iter(synthea.iter_pool_patients(out, man)))
    base_id, resources = expand_patient(lines, tile=0, seed=0)
    assert [json.loads(ln) for ln in lines] == resources  # tile 0 unchanged


def test_single_load_interface_streams_pool(mini_pool, monkeypatch):
    """`load --pool <dir> --scale N` streams the tiled corpus into the engine with no
    intermediate files: the expander line-source feeds the loader adapter directly."""
    from cqf_bench import expander, loading

    out, man = mini_pool
    k, max_pat = expander.resolve_tiles(man["scale"], scale=5)  # 3-patient pool → 2 tiles, cap 5
    assert (k, max_pat) == (2, 5)

    received = {"resources": 0, "put_urls": set()}

    def fake_http(method, url, *, body=None, headers, timeout):
        if method == "POST" and body:
            for e in json.loads(body).get("entry", []):
                received["resources"] += 1
                if e["request"]["method"] == "PUT":
                    received["put_urls"].add(e["request"]["url"])
        return (200, {}, b"{}")

    monkeypatch.setattr(loading, "_http", fake_http)
    cfg = loading.EngineConfig(name="fake", base_url="http://stub")  # infers bundle-rest
    src = lambda: expander.iter_expanded_lines(out, man, k, 0, max_pat)  # noqa: E731
    adapter = loading.make_adapter(cfg, 30.0, src)
    stats = adapter.load(out, expander.expanded_manifest(man, k, max_pat, 0),
                         lambda d, ph: None)

    streamed = sum(1 for _ in expander.iter_expanded_lines(out, man, k, 0, max_pat))
    assert stats["resources"] == streamed
    # every resource PUT by a unique id → tiling produced distinct, collision-free patients
    assert len(received["put_urls"]) == received["resources"]


def _iter_refs(node):
    if isinstance(node, dict):
        for k, v in node.items():
            if k == "reference" and isinstance(v, str):
                yield v
            else:
                yield from _iter_refs(v)
    elif isinstance(node, list):
        for x in node:
            yield from _iter_refs(x)


# ---- integration against the committed tiny pool (guarded) -----------------
TINY = Path(__file__).resolve().parents[1] / "bench" / "pools" / "tiny"


@pytest.mark.skipif(not (TINY / "manifest.json").exists(), reason="tiny pool not present")
def test_tiny_pool_is_one_file_and_hash_matches():
    """The shipped pool honors the single-file guarantee and its manifest hash is real."""
    man = json.loads((TINY / "manifest.json").read_text())
    assert man["layout"] == synthea.POOL_LAYOUT
    assert "shards" not in man
    assert len(list((TINY / "data").iterdir())) == 1
    data = TINY / man["data"]["file"]
    assert data.exists()
    assert man["pool_sha256"] == synthea.sha256_file(data)


@pytest.mark.skipif(not (TINY / "manifest.json").exists(), reason="tiny pool not present")
def test_tiny_pool_composes_k2():
    man = json.loads((TINY / "manifest.json").read_text())
    base = answerkey.tally(TINY, man)["queries"]
    K = 2
    pop = {qid: 0 for qid in base}
    ids = set()
    for base_id, _tile, resources in iter_expanded_with_base(TINY, man, K):
        for r in resources:
            key = f"{r['resourceType']}/{r['id']}"
            assert key not in ids
            ids.add(key)
        for qq in answerkey.seed_queries():
            if answerkey._qualifies(qq.result_type, qq.fn(resources)):
                pop[qq.id] += 1
    for qid in base:
        assert pop[qid] == K * base[qid]["population_count"], qid
