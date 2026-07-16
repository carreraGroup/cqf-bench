# Paper outline: A Credible, Composable Benchmark for CQL/FHIR Measure Evaluation

> Working notes for a later paper. Captures the thesis, the core argument, and the evidence
> we already have, so the writing has a spine. Not the paper itself.

**Tentative title:** *Keep the Good Stuff: A Composable, Verifiable Benchmark for Clinical
Quality Language Engines.*

**One-sentence thesis:** A benchmark earns credibility when its data is realistic, its answer
key is independently verifiable, and both survive scaling — and you can get all three at once
by shipping a small realistic corpus with a **deterministic, predicate-preserving tiling
expander**, so the analytic answer key computed at small scale provably holds at any scale.

---

## 1. Why benchmark credibility is the whole game

- A benchmark is an instrument of *trust*: vendors, researchers, and buyers act on its
  numbers. If it can be gamed, is irreproducible, or has no ground truth, it misinforms.
- The TPC lineage exists precisely to prevent author-flattering benchmarks: specified data
  generation, published validation output, disclosure rules, and independent audit.
- **The failure modes we must design against** (each becomes a requirement below):
  1. *No oracle* — the benchmark trusts the system-under-test's own answer (measures speed,
     not correctness). Example: single-engine CQL performance suites report the hit count the
     engine produced; a silently-wrong engine still "passes."
  2. *Author bias* — data/queries tuned (even unconsciously) to the author's engine.
  3. *Irreproducibility* — results can't be regenerated; data drifts across tool versions.
  4. *Unrealistic data* — uniform synthetic data flatters caches/planners and mispredicts
     real behavior.
  5. *Scale hand-waving* — small-scale correctness is asserted, large-scale is assumed.

## 2. The credibility requirements (and how we meet each)

| Requirement | Mechanism |
|---|---|
| Independent ground truth | **Tally oracle** (answers computed from data, not from the engine) + **cross-engine differential** (≥2 engines must agree with the tally) |
| Realistic data | **Synthea** (guideline-driven, correlated, skewed) — also the generator the comparison target (Blaze) uses, giving direct comparability |
| Neutrality / no author bias | Nothing bespoke to defend; publish **disclosed losses** (cases where our engine loses); hash-pinned, DOI'd artifacts; neutral governance |
| Reproducibility | Deterministic `(pool, scale, seed)` → identical patient set; `pool_sha256`; recorded Synthea recipe |
| Scale integrity | **Composability theorem** — answer key proven to hold at any scale, not assumed |

## 3. The core contribution: compress while keeping the good stuff

The engineering problem: realistic data is huge (measured **~3.7 MB/patient, ~3.6 TB for 1M
patients** with Synthea). You cannot regenerate millions per run, and you cannot store
terabytes. So you must *compress* the corpus — but naive compression throws away the very
things that make the benchmark meaningful.

**"The good stuff" = three properties that must survive compression + expansion:**
1. **Statistical fidelity** — the resource mix and the *selectivity spectrum* (patient-level
   code prevalence) that drive engine performance (Bloom filters, caches, planners).
2. **Referential integrity** — every intra-patient reference resolves; no dangling graph.
3. **A composable answer key** — the analytic ground truth, preserved exactly at scale.

Our method preserves all three:
- **Store** a small pool as full-fidelity NDJSON+zstd (measured 68× at zstd-19). *Show the
  format bake-off*: Parquet-blob is worse than ndjson+zstd; a lossy columnar re-inflate saves
  only ~2.5× but drops query-relevant fields (`Observation.component`), i.e. it does **not**
  keep the good stuff — a concrete cautionary example.
- **Expand** by deterministic tiling: rewrite ids + references per tile (integrity), hold
  predicate fields invariant (fidelity + composability).

This section doubles as a **tutorial**: a general recipe for compressing a benchmark corpus
without losing what makes it a benchmark — identify the invariants first, then choose a
storage+expansion scheme that provably preserves them.

## 4. The composability result (the technical heart)

**Claim.** Let a corpus at scale `N = k·|P|` be `k` deterministic tiles of a pool `P`, where
tiling (a) bijectively rewrites resource ids and all intra-patient references and (b) leaves
every field a query can predicate on unchanged. Then for any per-patient-context query `q`,
`population_count_q(k·P) = k · population_count_q(P)`, and each patient's per-patient value
equals its pool source's value.

- **Proof sketch.** Tiling is a disjoint union of `k` predicate-isomorphic copies; per-patient
  queries evaluate independently per patient; id-rewrite is a bijection that preserves the
  intra-patient reference graph, so join predicates evaluate identically. ∎
- **Scope / conditions.** Holds for per-patient-context queries (essentially all CQL measure
  logic). Cross-patient queries (rare in eCQMs) need separate treatment. Value-threshold and
  intra-patient reference-join predicates are covered because those fields are held invariant.
- **Relation to TPC-H.** Same "validate at SF=1, trust the generator" principle; our
  generator's determinism is what licenses trusting larger scales — but here the base rows are
  *real Synthea patients*, so we get realism the TPC generators lack.
- **Empirical validation (already have).** `tiny` pool (277 patients), K ∈ {1,2,3,10}, six
  query shapes: population counts match `k·base` exactly; id-uniqueness and zero dangling
  references verified; resource-mix scales exactly K×; per-tile predicate invariance holds.

## 5. Correctness architecture

- **Tally oracle**: answers computed from the data in a second, independent implementation
  (the same discipline as the repo's independent-oracle test). Predicates kept tally-able so
  the oracle is trustworthy.
- **Cross-engine differential**: ≥2 engines must agree with the tally; disagreements are
  adjudicated and become pinned findings. This is something a single-engine benchmark
  structurally cannot do.
- **Semantic precision as a contribution**: pinning under-specified CQL corners (null
  handling, `~` vs `=`, terminology matching) so "engines disagree" means a real defect, not
  spec ambiguity. (Include the real `~`/display-matching engine bug we found as a worked
  example.)

## 6. Realism & comparability

- Characterize the Synthea pool: selectivity spectrum (measured 3%→100% continuous),
  code-frequency skew (Gini), value distributions.
- Show it reproduces the comparison target's design points (pain code 72514-3 at 100%; body
  weight centered ~77 kg vs the 75.3 kg = 50% threshold used elsewhere) → direct
  comparability without curation.
- Two workloads: per-patient `Library/$evaluate` (also a **capability probe** — population-only
  engines surface as "unsupported," which is informative) and population `$evaluate-measure`
  (Blaze-comparable patients/s).

## 7. Evaluation plan (for the paper's results section)

- Engines: Mercury, HAPI/CQF Ruler, Blaze (population mode).
- Axes: scale (tiny → 100k+ via tiling), selectivity sweep across the measured spectrum,
  workload (per-patient vs population).
- Metrics: correctness (vs tally + differential agreement rate), latency (correctness-gated),
  scale-invariant throughput (patients/s) for comparability.
- Headline results: (a) composability holds on real engines at scale; (b) cross-engine
  correctness disagreements surfaced; (c) our numbers line up with the target's published
  patients/s; (d) *a disclosed loss* to establish neutrality.

## 8. Threats to validity / limitations

- Tiling repeats patients → content-level caching could flatter engines; mitigation =
  non-predicate jitter + sufficiently large pools; quantify the effect.
- Synthea realism ≠ real-world epidemiology (e.g. SDOH modules dominate high-prevalence
  conditions); we characterize, not claim clinical realism.
- Tally-able predicate constraint bounds query complexity (by design; it's what keeps the
  oracle trustworthy).
- Reproducibility depends on pinning the pool artifact (Synthea isn't byte-stable across
  versions) — hence the hash-pinned released pool, not "regenerate with Synthea vX."

## 9. Related work

TPC-H / TPC-DS (parametric data + validation + audit culture); Synthea (realistic synthetic
FHIR); Blaze CQL performance methodology (single-engine, Synthea, no oracle — the foil);
cqf-tooling / CQL test frameworks (correctness frameworks without a standardized corpus +
answer key + run rules).

## 10. Artifacts

Open pools (hash-pinned / DOI'd), the frozen answer keys, the harness, and the spec
(`docs/CQL_BENCHMARK_SPEC.md`, forthcoming) — everything needed to reproduce or extend, which
is itself part of the credibility argument.

---

### Evidence already in hand (fill the results section from these)
- Format bake-off numbers (raw / ndjson / gzip / zstd / parquet-blob / parquet-flat) and the
  per-patient → 1M extrapolation.
- Selectivity spectrum + value distributions from the profiler fingerprint.
- Composability + integrity table (K = 1,2,3,10) from the Phase A proof.
- The `~`/display-matching engine bug as the semantic-precision worked example.
