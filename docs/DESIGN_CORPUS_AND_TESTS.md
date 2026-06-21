# Design: Shared corpus and test catalog (data + tests)

**Status:** Ratified design — scope is *data model* and *test catalog* only.
Generation, load, and execution are deferred to follow-on specs and are
intentionally **out of scope** here.

**Supersedes** the per-scenario, selectivity-as-generation-knob model. See
`DESIGN_SHARED_CORPUS_AND_INLINE_ASSEMBLY.md` for the phasing/artifact context
this builds on.

---

## 0. The core inversion

Selectivity is **no longer a generation parameter**. We build **one substrate**
per patient, designed so every selectivity level and every predicate family
already has witnesses in it. Following TPC-H:

- **One corpus, fixed queries.** The only size axis is `scale` (patient count),
  analogous to TPC-H Scale Factor. Tables (per-patient resources) scale linearly
  with `scale`; proportions are invariant.
- **Selectivity = which predicate/ValueSet a test points at**, not a different
  dataset. "High/Medium/Low matching" is a property of the test, sampled from one
  substrate.
- **Selectivity has two axes** (see §1.5):
  - **Resource-level** (within a patient) — of a patient's resources, how many
    match. Drives per-`$evaluate` result size and cost.
  - **Patient-level** (across the population) — of all patients, how many
    qualify. Drives numerator/denominator and population-query cost. **Not every
    patient matches**; the corpus is deliberately heterogeneous.
- **Expected answers are known.** Because every attribute is a deterministic
  function of a per-resource rank, every test's result is exact and computable at
  generate time (written into `expected.yaml`), like TPC-H's known answer sets.

---

## 1. The substrate (per-patient data model)

Per patient: **1 `Patient`**, **D `Condition`s** (corpus *density*), **D linked
`Observation`s**, and a small **edge slot**. Terminology (ValueSets), CQL
Libraries, and FHIRHelpers are **shared once per corpus**, not per patient.

- **`D` (density)** — Conditions per patient. **Configurable; default 100** so
  that 20/50/80% and 30% land on whole numbers. At `scale=1000, D=100` the corpus
  is ~200k resources (D conditions + D observations + edges per patient).

### 1.1 Ranks

Each Condition `i` (0 ≤ i < D) gets:

- **Primary rank** `r = i`. Drives code band, status, linked-observation. These
  are intentionally **correlated** so semi-join/anti-join selectivity stays exact
  and easy to reason about.
- **Independent rank** `r2 = (a · r) mod D`, where `a` is a fixed multiplier
  **coprime to D** (e.g. `a = 37` for `D = 100`), making `r2` a deterministic
  permutation of `r`. Drives `recordedDate`. This is the **one independent
  dimension** — it makes compound predicates (CAP09) sample a genuinely smaller,
  still-exact fraction rather than collapsing to their tightest term.

### 1.2 Attributes (all deterministic functions of rank)

| Attribute | Rule (shown for D=100) | Sampled by |
|---|---|---|
| `code` (SNOMED) | r<20 → **band L**; r<50 → **band M**; r<80 → **band H**; else **OUT** | terminology selectivity |
| `clinicalStatus` | r<50 → `active`, else `inactive` | status predicates |
| linked `Observation` | r<50 → status `final`; r≥50 → status `cancelled`; code matches its Condition | semi-join / anti-join |
| `recordedDate` | **r2**<30 → `2024-…`; else `2010-…` | temporal / compound (independent) |
| `id` | `cond-{patient}-{r}` (length > 5, non-null) | id-length / null-id predicates |

One representative SNOMED code per band (membership is all that matters):

| Band | Range (D=100) | Code | In VS_Low | In VS_Med | In VS_High |
|---|---|---|---|---|---|
| L | r<20 | `38341003` Hypertension | ✓ | ✓ | ✓ |
| M | 20≤r<50 | `73211009` Diabetes | – | ✓ | ✓ |
| H | 50≤r<80 | `195967001` Asthma | – | – | ✓ |
| OUT | 80≤r<100 | `90000001` (non-matching) | – | – | – |

### 1.3 Nested ValueSets (the H/M/L knob)

| ValueSet | Includes | Matches |
|---|---|---|
| `VS_Low`  | {Hypertension} | **20%** (band L) |
| `VS_Med`  | {Hypertension, Diabetes} | **50%** (L∪M) |
| `VS_High` | {Hypertension, Diabetes, Asthma} | **80%** (L∪M∪H) |

A test selects its level purely by pointing at `VS_Low | VS_Med | VS_High` over
the same physical Conditions. Non-terminology predicates use their own field
(`clinicalStatus`, `recordedDate`, linked `Observation`).

### 1.5 Patient-level (population) selectivity — heterogeneous population

§1.1–1.3 describe **one patient's** internal mix (resource-level selectivity).
On its own that makes *every* patient a qualifier, so any population query
returns 100% — unrealistic. The population axis fixes this: patients are
**heterogeneous**, built from a small set of **archetypes** chosen by a per-patient
**rank `R`** (the patient index), in fixed, configurable proportions.

Each archetype keeps only some resource bands "live"; the rest are **downgraded
to OUT codes**, so the patient neither matches that VS nor qualifies for that
cohort. This nests the cohort structure one level up (mirroring VS_Low ⊂ Med ⊂
High):

| Archetype | Default share | Live bands | Qualifies cohort | Per-patient VS_Low/Med/High |
|---|---|---|---|---|
| `pL`   | 20% | L, M, H | Low, Med, High | 20 / 50 / 80 |
| `pM`   | 30% | M, H | Med, High | 0 / 30 / 60 |
| `pH`   | 30% | H | High only | 0 / 0 / 30 |
| `pOUT` | 20% | — (none) | **none (non-qualifier)** | 0 / 0 / 0 |

Resulting **population selectivity** (fraction of patients qualifying a cohort
query such as `exists([Condition: VS_x])`): **VS_Low = 20%, VS_Med = 50%,
VS_High = 80%**, with **20% non-qualifiers** — configurable via the archetype
cut points. Per-patient expected counts now depend on archetype but remain
**exact** (validated per patient).

**Patient selector (harness).** Each scenario declares which population it runs
over so resource-level tests can isolate from the population mix:
`all` (default) · `qualifiers` (skip pOUT) · a specific `cohort_band`. This is a
metadata field; execution semantics are designed in the execute spec.

**Population/measure family is deferred.** This phase only makes the population
heterogeneous so per-patient tests run over a realistic mix and population
selectivity is *available*. Dedicated `$evaluate-measure` / cohort numerator-
denominator scenarios are a follow-on (see §5).

**Generation impact: none of note.** The generator builds **K archetype
templates** (~4) once instead of one, then stamps each patient with the
archetype its rank selects. Build stays in the millisecond range; the streaming
stamp is unchanged (confirmed in `scripts/prototype_corpus_gen.py`).

### 1.6 Edge slot (inline-only)

A small fixed set (default **2/patient**, excluded from the D% math):

- 1 Condition with **no `id`**.
- 1 Condition with **null/absent `code`**.

These are **inline-only**: a resident FHIR server assigns an `id` on store, so
"missing id" cannot be a preload test. Tests that depend on the edge slot
(CAP11) exist only in the `-I` variant.

---

## 2. Preload vs inline

Both deliver the **same logical workload**; only delivery differs.

- **-P (preload):** substrate is resident. The request names
  `subject=Patient/{p}`; the engine reads stored data. Requires
  `resident_data_load` + `resident_execute`.
- **-I (inline):** generation **extracts patient `p`'s slice from the one
  corpus** and ships it in the request body (`Parameters` + data bundle). Same
  Conditions, same expected answer — measuring in-request execution cost.
  Requires `inline_bundle_execute`. Inline bodies are **compiled at generate
  time**, never assembled at execute time.

`-P` and `-I` are therefore no longer two separately-conceived datasets: `-I` is
literally the per-patient projection of the `-P` substrate (plus the edge slot
where applicable).

---

## 3. Test catalog

Capability families keep their CQL intent. **Selectivity bands (`-L/-M/-H`) are
added only to result-shaping families**; structural families run at one
documented level. Each scenario carries a `band` field that selects its
ValueSet/predicate — a fixed test (TPC-H style), not a runtime dial.

Per-patient expected counts shown for **D=100** and a **`pL` (full qualifier)
patient**; values for other archetypes scale down per §1.5 (e.g. CAP02-Low is
20 on `pL` but 0 on `pM/pH/pOUT`). Generation writes exact per-archetype values
into `expected.yaml`, and each scenario's `patient_selector` (§1.5) decides which
population it runs over.

| Family | CQL feature | Bands | Predicate | Expected/patient |
|---|---|---|---|---|
| **CAP01** | Count full scan | — (baseline) | `Count([Condition])` | 100 |
| **CAP02** | Terminology retrieve | L/M/H | `Count([Condition: VS_x])` | 20 / 50 / 80 |
| **CAP03** | Where-predicate | L/M/H | `Count([Condition] where code in VS_x)` | 20 / 50 / 80 |
| **CAP04** | Projection `return` | L/M/H | `[Condition: VS_x] return id` | 20 / 50 / 80 |
| **CAP05** | Tuple from define | — (M) | tuple over `VS_Med` | 50 |
| **CAP06** | Semi-join `with` | — | `Condition with Observation (final, code~)` | 50 |
| **CAP07** | Anti-join `without` | — | `Condition without Observation (cancelled, code~)` | 50 |
| **CAP08** | Sort | — (M) | `[Condition: VS_Med] sort by id` | 50 |
| **CAP09** | Compound predicate | — | code∈VS_High ∧ 2024 ∧ active ∧ len(id)>5 | 16 (r<50 ∧ r2<30) |
| **CAP10** | Exists (short-circuit) | none/some | `exists([Condition: VS_x])` | false / true |
| **CAP11** | Let / null-id | — (**-I only**) | `let id … where id is not null` | D − (null-id edges) |

Notes:
- **CAP09** uses the independent `r2` dimension, so its compound selectivity
  (16%) is smaller than its tightest single term (active = 50%) — exact count
  computed from materialized data (verified in the prototype).
- **CAP10** is a single boolean `exists([Condition: VS_High])` scenario — true for
  qualifier archetypes (`pL/pM/pH`), false for non-qualifiers (`pOUT`); the
  population mix supplies both outcomes, so no separate none/some bands are needed.
- **CAP11** is inline-only (depends on the null-id edge slot).

### 3.1 Scenario count

Each row above is materialized as `{P, I}` except CAP11 (`I` only):

- Banded families (CAP02/03/04 × 3 bands) = 9 × 2 = **18**
- Structural + exists (CAP01/05/06/07/08/09/10) = 7 × 2 = **14**
- CAP11 (`I` only) = **1**

**33 capability scenarios** (implemented in `cqf_bench/catalog.py`; vs 22 today).
`generate` emits per scenario: a CQL Library, the target ValueSets, an
`expected/<id>.yaml` (exact per-archetype answer), and per-archetype inline-data
templates. CONF (conformance) scenarios are unchanged and out of scope here.

---

## 4. What is now true by construction

1. **One substrate**, a handful of archetypes; no per-scenario data.
2. **Selectivity is data-design + predicate**, fixed per test, swept via bands —
   no generation knob, no per-scenario reshaping. **Two axes**: resource-level
   (within patient) and patient-level (population), both banded 20/50/80.
3. **The population is heterogeneous** — ~20% of patients qualify nothing; per-
   patient tests run over a realistic mix via each scenario's `patient_selector`.
4. **Scale is the only size axis**; proportions are invariant across `scale`.
5. **Expected answers are exact** per archetype, derivable from rank rules.
6. **-I is a projection of -P** plus the inline-only edge slot.

---

## 5. Generation model (validated) and deferred specs

**Generation = a spec, not a dataset.** Because the corpus is fully deterministic
(K archetype templates + rank rules), generation emits a tiny **spec** (~KB) plus
the archetype templates; patients are produced by a cheap **streaming stamp**
(string substitution + optional selectivity-invariant variation). Measured in
`scripts/prototype_corpus_gen.py`: build ~8 ms; ~5k patients/s with variation;
100k patients ≈ 20 s / 5.2 GB raw / **59× gzip (264× zstd)**. Two modes:

- **Spec mode (default):** never materialize; load stream-stamps on the fly.
  Required for millions–tens of millions of patients (the expansion never lands
  on disk). The spec *is* the reproducible generated result.
- **Materialized mode (on demand):** emit NDJSON (optionally zstd) when an engine
  needs files or you want a frozen, inspectable artifact.

**Materializer emits both ingestion envelopes** from the same stamped stream, so
both bulk and non-bulk engines are supported (selection is a load-time
engine-config knob):
- **bulk:** NDJSON (FHIR Bulk Data), grouped by type / patient-shard, for `$import`.
- **non-bulk:** transaction/collection `Bundle`s per patient (batched) for REST `POST`.

Deferred follow-on specs:

- **Load** — bulk-ndjson vs bundle-rest as an **engine-config capability knob**;
  load the shared corpus once, O(scale); content-addressed skip.
- **Execution** — resident vs inline ordering; `patient_selector` semantics;
  per-band and per-archetype reporting.
- **Population/measure family** — dedicated `$evaluate-measure` / cohort
  numerator-denominator scenarios exercising the patient-level axis (§1.5).

*End — data + test design, ratified (two-axis selectivity; generation validated).*
