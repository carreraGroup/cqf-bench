"""Load library — stream a generated corpus into one or more engines.

No Docker, no container assumptions: every engine is just a `base_url` that may
be local or remote. Adapters stream-transform the canonical by-patient NDJSON
corpus into each engine's ingestion shape:

  * BulkNdjsonStreamAdapter — Mercury `POST /api/ingest-stream` (one gzipped
    NDJSON stream per resourceType, async job, poll to completion).
  * BundleRestAdapter — transaction `Bundle` POST (CQF Ruler / generic FHIR),
    client-assigned-id PUT upsert so reloads are idempotent.
"""
from __future__ import annotations

import gzip
import http.client
import io
import json
import os
import re
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Iterator

import yaml

from .artifacts import resource_sha256
from .status import ERROR, TIMEOUT

ProgressCb = Callable[[int, str], None]  # (resources_done_delta, phase)


# ---- corpus reading ---------------------------------------------------------
def _open_data(path: Path):
    if path.suffix == ".gz":
        return gzip.open(path, "rt")
    if path.suffix == ".zst":
        import zstandard
        return io.TextIOWrapper(zstandard.ZstdDecompressor().stream_reader(open(path, "rb")))
    return open(path, "rt")


def iter_lines(corpus_dir: Path, manifest: dict) -> Iterator[tuple[str, str]]:
    """Yield (resourceType, raw_json_line) streaming over the corpus data file.

    A pool/corpus is always exactly one compact file (see
    :func:`cqf_bench.synthea.compact_pool`), so there is nothing to iterate across.
    """
    with _open_data(corpus_dir / manifest["data"]["file"]) as fh:
        for line in fh:
            line = line.rstrip("\n")
            if not line:
                continue
            # cheap resourceType sniff without full parse
            i = line.find('"resourceType":"')
            if i == -1:
                continue
            j = line.find('"', i + 16)
            yield line[i + 16:j], line


def total_resources(manifest: dict) -> int:
    # Synthea pools have variable per-patient resource counts, so the total is stored
    # in the manifest rather than derived from a constant per-patient figure.
    stored = manifest.get("total_resources")
    if stored is not None:
        return int(stored)
    return round(manifest["scale"] * manifest.get("resources_per_patient", 0))


# ---- engine config ----------------------------------------------------------
@dataclass
class EngineConfig:
    name: str
    base_url: str
    adapter: str = "generic-cqf"
    fhir_base_path: str = "/fhir"
    data_base_path: str = "/fhir"
    cqf_base_path: str = "/fhir"
    headers: dict = field(default_factory=dict)
    load: dict = field(default_factory=dict)
    version: str = "unknown"
    storage_identity: str = ""
    target_config: dict = field(default_factory=dict)
    validation: dict = field(default_factory=dict)
    isolation: str = "unknown"
    snapshot: dict = field(default_factory=dict)
    capability_hints: list[str] = field(default_factory=list)
    disabled: bool = False

    @classmethod
    def from_dict(cls, d: dict) -> "EngineConfig":
        return cls(
            name=d["name"], base_url=d["base_url"].rstrip("/"),
            adapter=d.get("adapter", "generic-cqf"),
            fhir_base_path=d.get("fhir_base_path", "/fhir"),
            data_base_path=d.get("data_base_path", d.get("fhir_base_path", "/fhir")),
            cqf_base_path=d.get("cqf_base_path", d.get("fhir_base_path", "/fhir")),
            headers=d.get("headers", {}) or {},
            load=d.get("load", {}) or {}, version=str(d.get("version", "unknown")),
            storage_identity=str(d.get("storage_identity", "")),
            target_config=d.get("target_config", {}) or {},
            validation=d.get("validation", {}) or {},
            isolation=str(d.get("isolation", "unknown")),
            snapshot=d.get("snapshot", {}) or {},
            capability_hints=list(d.get("capability_hints", []) or []),
            disabled=bool(d.get("disabled", False)),
        )

    def load_mode(self) -> str:
        if self.load.get("mode"):
            return self.load["mode"]
        # infer from adapter
        if self.adapter == "mercury-cqf":
            return "bulk-ndjson"
        return "bundle-rest"


def _expand_headers(engine: EngineConfig) -> None:
    """Replace ``${VAR}`` in header values from the environment; unset is an error."""
    def value(match: re.Match) -> str:
        if not os.environ.get(match[1]):
            raise SystemExit(f"engine {engine.name}: environment variable {match[1]} is not set "
                             "(used in headers)")
        return os.environ[match[1]]

    engine.headers = {k: re.sub(r"\$\{(\w+)\}", value, str(v))
                      for k, v in engine.headers.items()}


def load_engines(path: Path, only: list[str]) -> list[EngineConfig]:
    """Load engines from YAML; filter by --engine names, else drop disabled."""
    doc = yaml.safe_load(path.read_text()) or {}
    engines = [EngineConfig.from_dict(e) for e in doc.get("engines", [])]
    if only:
        want = set(only)
        engines = [e for e in engines if e.name in want]
        missing = want - {e.name for e in engines}
        if missing:
            raise SystemExit(f"--engine not found in {path}: {', '.join(sorted(missing))}")
    else:
        engines = [e for e in engines if not e.disabled]
    for engine in engines:  # after filtering: an unselected engine's token is not needed
        _expand_headers(engine)
    return engines


# ---- HTTP helper ------------------------------------------------------------
def _http(method: str, url: str, *, body: bytes | None = None, headers: dict, timeout: float) -> tuple[int, dict, bytes]:
    req = urllib.request.Request(url, data=body, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, dict(resp.headers), resp.read()
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers or {}), e.read()


# What `_http` raises when no HTTP response arrives (URLError and TimeoutError are OSErrors).
REQUEST_FAILURES = (OSError, http.client.HTTPException)


def describe_failure(exc: Exception) -> tuple[str, str]:
    """Classify a :data:`REQUEST_FAILURES` exception as ``(TIMEOUT | ERROR, message)``."""
    reason = getattr(exc, "reason", None)  # URLError wraps connect timeouts
    if isinstance(exc, TimeoutError) or isinstance(reason, TimeoutError):
        return TIMEOUT, "request timed out"
    return ERROR, f"request failed: {reason or exc or type(exc).__name__}"


# ---- adapters ---------------------------------------------------------------
class LoadAdapter:
    def __init__(self, cfg: EngineConfig, timeout: float = 120.0,
                 line_source: Callable[[], Iterator[tuple[str, str]]] | None = None):
        self.cfg = cfg
        self.timeout = timeout
        # Optional injected source: a zero-arg factory returning a *fresh* (rtype, line)
        # iterator. When set, the adapter streams from it instead of reading the data file from
        # disk — this is how the tiling expander feeds the loader with no intermediate
        # files (one command: generate-at-scale + load).
        self._line_source = line_source

    def _lines(self, corpus_dir: Path, manifest: dict) -> Iterator[tuple[str, str]]:
        if self._line_source is not None:
            return self._line_source()
        return iter_lines(corpus_dir, manifest)

    def load(self, corpus_dir: Path, manifest: dict, progress: ProgressCb) -> dict:
        raise NotImplementedError

    def discover(self) -> dict:
        """Discover the target surface without mutating it."""
        url = self.cfg.base_url + self.cfg.fhir_base_path + "/metadata"
        status, headers, body = _http("GET", url, headers=self.cfg.headers, timeout=self.timeout)
        return {"status": status, "url": url, "headers": headers,
                "body_bytes": len(body), "ok": 200 <= status < 300}

    def prepare(self, corpus_dir: Path, manifest: dict, progress: ProgressCb) -> dict:
        """Prepare patient data; setup timing stays outside query timing."""
        return self.load(corpus_dir, manifest, progress)

    def validate(self, corpus_dir: Path, manifest: dict) -> dict:
        """Return explicit preparation evidence; base adapters cannot verify identity."""
        return {"verified": False, "level": "unsupported",
                "reason": "adapter has no target validation implementation"}


class _Chunk:
    """A growing gzipped NDJSON buffer for one resourceType, flushed at a byte cap."""
    __slots__ = ("gz", "buf", "uncompressed", "count")

    def __init__(self):
        self.buf = io.BytesIO()
        self.gz = gzip.GzipFile(fileobj=self.buf, mode="wb")
        self.uncompressed = 0
        self.count = 0

    def add(self, data: bytes) -> None:
        self.gz.write(data)
        self.uncompressed += len(data)
        self.count += 1

    def payload(self) -> bytes:
        self.gz.close()
        return self.buf.getvalue()


class BulkNdjsonStreamAdapter(LoadAdapter):
    """Mercury /api/ingest-stream: gzipped NDJSON streamed per resourceType.

    Each request is capped (uncompressed) below the server body limit; a type's
    data is split across as many requests/jobs as needed.
    """

    def load(self, corpus_dir: Path, manifest: dict, progress: ProgressCb) -> dict:
        base = self.cfg.base_url + self.cfg.data_base_path
        # Per-request cap on *uncompressed* bytes. Patched Mercury raises the
        # ingest body limit to MERCURY_MAX_INGEST_BYTES (default 64 MiB), so 16 MiB
        # chunks keep request counts low with headroom; tune via load.max_request_bytes.
        cap = int(self.cfg.load.get("max_request_bytes", 16_000_000))
        # Bound concurrent ingest jobs: enough to parallelize the server's lock-free
        # row-building across cores, but not so many that resident chunks bloat memory.
        max_inflight = max(1, int(self.cfg.load.get("max_inflight_jobs", 6)))
        job_timeout = float(self.cfg.load.get("job_timeout_seconds", 3600))
        chunks: dict[str, _Chunk] = {}
        counts: dict[str, int] = {}
        inflight: list[tuple[str, str]] = []
        total_requests = 0

        def poll_done(rtype: str, job: str) -> None:
            url = base + "/ingest-jobs/" + job
            deadline = time.monotonic() + job_timeout
            while True:
                code, _, resp = _http("GET", url, headers=self.cfg.headers, timeout=self.timeout)
                if not 200 <= code < 300:  # e.g. the server restarted and lost the job
                    raise RuntimeError(f"{rtype} ingest job {job} HTTP {code}: {resp[:200]!r}")
                st = str(json.loads(resp or b"{}").get("status", ""))
                progress(0, f"ingesting {rtype}")
                if st.lower() == "completed":
                    return
                if st.lower() in ("failed", "error", "cancelled", "canceled", "aborted"):
                    raise RuntimeError(f"{rtype} ingest job {job} {st}: {resp[:200]!r}")
                if time.monotonic() >= deadline:
                    raise RuntimeError(f"{rtype} ingest job {job} still {st or 'unknown'!r} "
                                       f"after {job_timeout:.0f}s (load.job_timeout_seconds)")
                time.sleep(0.2)

        def send(rtype: str, chunk: _Chunk) -> None:
            nonlocal total_requests
            headers = {"Content-Type": "application/x-ndjson", "Content-Encoding": "gzip",
                       "X-Resource-Type": rtype, **self.cfg.headers}
            status, hdrs, resp = _http("POST", base + "/ingest-stream", body=chunk.payload(),
                                       headers=headers, timeout=self.timeout)
            if status not in (200, 202):
                raise RuntimeError(f"{rtype} ingest-stream HTTP {status}: {resp[:200]!r}")
            total_requests += 1
            job = json.loads(resp or b"{}").get("jobId") or hdrs.get("Content-Location", "").rsplit("/", 1)[-1]
            if job:
                inflight.append((rtype, job))
            while len(inflight) >= max_inflight:
                poll_done(*inflight.pop(0))

        for rtype, line in self._lines(corpus_dir, manifest):
            ch = chunks.get(rtype)
            if ch is None:
                ch = chunks[rtype] = _Chunk()
                counts.setdefault(rtype, 0)
            ch.add(line.encode() + b"\n")
            counts[rtype] += 1
            progress(1, "uploading")
            if ch.uncompressed >= cap:
                send(rtype, ch)
                chunks[rtype] = _Chunk()

        for rtype, ch in chunks.items():
            if ch.count or ch.uncompressed:
                send(rtype, ch)
        while inflight:
            poll_done(*inflight.pop(0))
        return {"resources": sum(counts.values()), "by_type": counts, "requests": total_requests}

    def validate(self, corpus_dir: Path, manifest: dict) -> dict:
        """Use the engine's FHIR read surface for post-bulk identity checks."""
        return BundleRestAdapter(self.cfg, self.timeout).validate(corpus_dir, manifest)


class BundleRestAdapter(LoadAdapter):
    """Transaction Bundle POST with PUT-upsert entries (CQF Ruler / generic FHIR)."""

    def load(self, corpus_dir: Path, manifest: dict, progress: ProgressCb) -> dict:
        cfg = self.cfg
        path = cfg.load.get("path", cfg.fhir_base_path)
        batch_size = int(cfg.load.get("batch_size", 200))
        btype = cfg.load.get("bundle_type", "transaction")
        url = cfg.base_url + path
        headers = {"Content-Type": "application/fhir+json", **cfg.headers}

        entries: list[dict] = []
        sent = 0

        def flush():
            nonlocal sent
            if not entries:
                return
            bundle = {"resourceType": "Bundle", "type": btype, "entry": entries.copy()}
            status, _, resp = _http("POST", url, body=json.dumps(bundle).encode(),
                                    headers=headers, timeout=self.timeout)
            if status not in (200, 201):
                raise RuntimeError(f"bundle POST HTTP {status}: {resp[:200]!r}")
            sent += len(entries)
            progress(len(entries), "posting")
            entries.clear()

        for rtype, line in self._lines(corpus_dir, manifest):
            res = json.loads(line)
            entry = {"resource": res}
            if "id" in res:
                entry["request"] = {"method": "PUT", "url": f"{rtype}/{res['id']}"}
            else:
                entry["request"] = {"method": "POST", "url": rtype}
            entries.append(entry)
            if len(entries) >= batch_size:
                flush()
        flush()
        return {"resources": sent}

    def validate(self, corpus_dir: Path, manifest: dict) -> dict:
        """Validate resource counts and optional deterministic content checks.

        Counts alone are deliberately insufficient. A verified result requires
        at least one configured content check, such as a stable Patient resource
        hash or a known resource identity/content pair.
        """
        validation = self.cfg.validation or {}
        if validation.get("mode") != "fhir-counts+content":
            return {"verified": False, "level": "counts-only-disabled",
                    "reason": "configure validation.mode=fhir-counts+content"}
        expected = manifest.get("by_type") or {}
        if not expected:
            return {"verified": False, "level": "no-expected-counts",
                    "reason": "dataset manifest has no resource counts by type"}
        count_evidence: dict[str, dict] = {}
        counts_ok = True
        base = self.cfg.base_url + self.cfg.fhir_base_path
        for rtype, want in expected.items():
            url = f"{base}/{rtype}?_summary=count"
            status, _headers, body = _http("GET", url, headers=self.cfg.headers, timeout=self.timeout)
            got = None
            if 200 <= status < 300:
                try:
                    got = json.loads(body or b"{}").get("total")
                except (TypeError, ValueError):
                    got = None
            count_evidence[rtype] = {"expected": want, "actual": got, "status": status}
            counts_ok = counts_ok and got == want

        checks = validation.get("checks", []) or []
        content_evidence = []
        content_ok = bool(checks)
        for check in checks:
            path = check.get("path")
            expected_hash = check.get("sha256")
            if not path or not expected_hash:
                content_ok = False
                content_evidence.append({"path": path, "ok": False, "reason": "path and sha256 required"})
                continue
            url = base + "/" + str(path).lstrip("/")
            status, _headers, body = _http("GET", url, headers=self.cfg.headers, timeout=self.timeout)
            actual_hash = None
            if 200 <= status < 300:
                try:
                    actual_hash = resource_sha256(json.loads(body))
                except (AttributeError, TypeError, ValueError):
                    actual_hash = None
            ok = status == 200 and actual_hash == expected_hash
            content_ok = content_ok and ok
            content_evidence.append({"path": path, "status": status,
                                     "expected_sha256": expected_hash,
                                     "actual_sha256": actual_hash, "ok": ok})
        return {
            "verified": counts_ok and content_ok,
            "level": "counts-and-content",
            "counts": count_evidence,
            "content": content_evidence,
            "reason": None if counts_ok and content_ok else "count or content mismatch",
        }


def make_adapter(cfg: EngineConfig, timeout: float,
                 line_source: Callable[[], Iterator[tuple[str, str]]] | None = None) -> LoadAdapter:
    mode = cfg.load_mode()
    if mode == "bulk-ndjson":
        return BulkNdjsonStreamAdapter(cfg, timeout, line_source)
    if mode == "bundle-rest":
        return BundleRestAdapter(cfg, timeout, line_source)
    raise ValueError(f"unknown load mode {mode!r} for engine {cfg.name}")
