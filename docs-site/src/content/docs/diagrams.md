---
title: Diagrams
description: Architecture and workflow diagrams for CQF Bench — workflow, adapters, suite structure, and result scoring.
---

Visual overview of how CQF Bench is structured and how a run flows from suite
definition to reports. Diagrams render in the browser via
[Mermaid](https://mermaid.js.org/) using the docs site's local markdown content
override.

## 1. CQF Bench workflow

**What it shows:** the end-to-end path from the shipped Synthea pool to reports. A
maintainer builds the pool once (dashed, off to the left); a normal run is just
load → execute → report, with the engine under test on the right.

```mermaid
flowchart LR
  subgraph Maintainer [Maintainer builds once]
    SYN[(Synthea<br/>FHIR output)] -.-> BP[build_pool.py]
    BP -.-> POOL[(reference pool<br/>+ answer key)]
  end

  subgraph Load
    POOL --> LOAD[load.py<br/>--pool --scale N]
    LOAD --> EXP[tiling expander<br/>stream]
    EXP --> ENG[(Engine<br/>under test)]
  end

  subgraph Execute
    POOL --> EXEC[execute_synthea.py]
    QC[querycatalog<br/>Q01–Q09 CQL] --> EXEC
    EXEC <--> ENG
    EXEC --> SCORE{score:<br/>vs tally + differential}
  end

  SCORE --> RJSON["results/&lt;engine&gt;.json"]
  RJSON --> REPORT[report.py]
  REPORT --> RHTML[results/report.html]
  REPORT --> RMD[results/report.md]
```

## 2. Engine adapter architecture

**What it shows:** a single engine-neutral scenario is translated by a per-engine
adapter into the concrete request each server expects. Every check is attempted
against every engine — there is no capability gate; an operation the engine doesn't
implement simply lands in the `unsupported` bucket.

```mermaid
flowchart TB
  SCEN[Engine-neutral scenario<br/>method • path • query • payload]

  SCEN --> ADP[Adapter]

  subgraph hooks [Adapter hooks]
    direction LR
    AM[adapt_method] --> AP[adapt_path] --> AQ[adapt_query]
    AQ --> APL[adapt_payload] --> PFQ[payload_from_query]
  end

  ADP --> AM
  PFQ --> REQ[Concrete HTTP request]

  REQ --> G[generic-cqf]
  REQ --> H[hapi-cqf-ruler<br/>GET→POST, instance ops]
  REQ --> M[mercury-cqf<br/>canonical normalize]
```

## 3. Check structure

**What it shows:** the two check families and where each is authored — the `Q##`
query set (pool-backed in code, fixture-backed as folders) and the CONF probes as
folders.

```mermaid
flowchart TD
  CONFSRC[suite.yaml<br/>suite_id • defaults • CONF scenario_ids] --> CONF[Conformance<br/>CONF###]
  CONF --> CFILES[scenario folder<br/>scenario.yaml<br/>method • path • expected_http]
  CFILES --> HS[classify HTTP status<br/>REST framework, untimed]

  subgraph QSET [Q## query set — one namespace, two execution styles]
    AK[cqf_bench/answerkey.py<br/>tally oracle] --> QP[Pool-backed<br/>Q01–Q09]
    QC[cqf_bench/querycatalog.py<br/>BenchSynthea CQL] --> QP
    QP --> PP[per-patient Library/$evaluate<br/>vs tally + differential]

    FSRC[imported fixtures<br/>via import_blaze_fixtures.py] --> QF[Fixture-backed<br/>Q10–Q19]
    QF --> BFILES[scenario folder<br/>bundle • library.cql<br/>provenance • expected count]
    BFILES --> POP[$evaluate-measure on a fresh engine<br/>vs published count]
  end

  POOL[(Synthea pool<br/>+ answer-key.json)] --> AK
```

## 4. Result comparison flow

**What it shows:** how per-request outcomes roll up into the side-by-side matrices,
emphasizing that timing only flows from PASS rows.

```mermaid
flowchart LR
  REQ[Per-request outcome] --> CLASS{Classify by<br/>expected_http}

  CLASS -->|2xx| OK[success]
  CLASS -->|422| UNS[unsupported]
  CLASS -->|other 4xx| WARN[warning]
  CLASS -->|5xx / timeout| FAIL[fail]

  OK --> VAL{Agrees with tally<br/>for the patient?}
  VAL -- yes --> PASS[PASS<br/>+ record timing]
  VAL -- no --> XFAIL[FAIL<br/>no timing]

  PASS --> MATRIX[Engine column group:<br/>Result • Time • Note]
  XFAIL --> MATRIX
  UNS --> MATRIX
  WARN --> MATRIX
  FAIL --> MATRIX

  MATRIX --> CMP[Side-by-side matrix<br/>across engines]
```

## Editing diagrams

The Mermaid blocks above are the source of truth. To change a diagram, edit this
page and run `npm run dev` in `docs-site/` to preview. For static SVG exports
(e.g. for slides), use the [Mermaid Live Editor](https://mermaid.live/) or the
[`mmdc` CLI](https://github.com/mermaid-js/mermaid-cli).

Mermaid rendering is implemented in
`docs-site/src/components/MarkdownContent.astro` and applies to fenced code
blocks with language `mermaid`.
