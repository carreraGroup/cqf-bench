---
title: Installation
description: Prerequisites, repository setup, and the Python environment for CQF Bench.
---

CQF Bench is distributed as a Git repository of Python scripts and YAML
configuration. There is no package to install from a registry today; you run it
from a checkout of the repo.

## Prerequisites

| Requirement | Notes |
| --- | --- |
| **Python 3.10+** | The scripts target 3.10+ (`requires-python = ">=3.10"`). |
| **Git** | To clone the repository. |
| **Docker** (recommended) | Used to run target engines locally via the tracked `compose.yaml` (Docker Compose). Optional if you point at remote endpoints. |

The only Python runtime dependency is **PyYAML**.

## 1. Clone the repository

```bash
git clone https://github.com/carreraGroup/cqf-bench.git
cd cqf-bench
```

## 2. Bootstrap the Python environment

The bootstrap script creates a `.venv` virtual environment and installs
dependencies:

```bash
scripts/bootstrap_python_env.sh --recreate
source .venv/bin/activate
```

If you prefer to manage the environment yourself:

```bash
python -m venv .venv
source .venv/bin/activate
pip install PyYAML
```

## 3. Create local configuration

CQF Bench separates tracked example files from local, gitignored files so that
machine-specific values never get committed.

```bash
# Engine configuration
cp bench/config/engines.example.yaml bench/config/local.engines.yaml
```

| File | Tracked | Purpose |
| --- | --- | --- |
| `bench/config/engines.example.yaml` | Yes | Template engine config with localhost-friendly defaults. |
| `bench/config/local.engines.yaml` | No (gitignored) | Local engine config used for actual runs. |

See the [Configuration Reference](/cqf-bench/reference/configuration/) for the
full schema of these files.

## 4. Provide credentials via environment variables

Engine headers support `${VAR}` expansion, so secrets stay out of config files.
Copy the example env file and fill in real values:

```bash
cp .env.example .env
# then export the variables into your shell, e.g.
export ENGINE_BEARER_TOKEN="..."   # set when your engine requires auth
```

For example, a remote engine in your config might reference a token:

```yaml
headers:
  Authorization: Bearer ${ENGINE_BEARER_TOKEN}
```

## 5. Stand up an engine

The pipeline scripts do no Docker management — you start the engine yourself and
point the engine config at the running endpoint. The fastest path to a working
engine is the open-source HAPI CQF Ruler image, started via the tracked
`compose.yaml` from the repo root:

```bash
docker compose up -d hapi-cqf-ruler

# health check (JVM startup ~1-2 min); expect HTTP 200
curl http://localhost:8081/fhir/metadata
```

Stop and remove the engines with `docker compose down`. Engines pointed at
remote endpoints are managed outside CQF Bench; you only need them to be
reachable from where you run the scripts.

Alternatively, with `docker run`:

```bash
docker run -d --name hapi-cqf-ruler -p 8081:8080 \
  --user root -v cqf-bench-hapi-data:/data \
  -e spring.datasource.url=jdbc:h2:file:/data/h2/cqf-ruler \
  -e hapi.fhir.cql_enabled=true alphora/cqf-ruler:latest
```

## 6. Verify your setup

Confirm that all scripts compile:

```bash
python -m compileall scripts cqf_bench
```

If you have `pytest` installed, you can also run the test suite, which exercises
the pool, tiling expander, answer key, and scenario families:

```bash
pytest
```

:::note
CQF Bench is invoked via `python scripts/...` from a clone of this repository.
There is no published `pip` or `pipx` package yet.
:::

## Next steps

- [Getting Started](/cqf-bench/getting-started/) — run the suite end to end.
- [Core Concepts](/cqf-bench/concepts/) — understand the model before scaling up.
