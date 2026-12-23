# Clinical measure pilot package

This directory intentionally contains no external CMS/MADiE content. The pilot
is fetched on demand by a maintainer after rights, source revision, model version,
measurement period, dependency closure, and expected-result provenance are
reviewed.

Fetch the official CMS 2025 content into the private user cache (nothing is
written into this repository):

```sh
python scripts/fetch_measure_package.py --measure CMS153FHIRChlamydiaScreening
```

The fetch manifest records the repository, immutable commit, license hash,
measure resource, and MADiE test-case directory. A different official source
can be selected with `--repo` and `--ref`; pass a 40-hex commit for a fully
reproducible fetch.

Expected package shape:

```text
pilot-package/
├── manifest.yaml
├── resources/
│   ├── Measure/<id>.json
│   ├── Library/<id>.json
│   └── ValueSet/<id>.json
└── expected-results.json
```

Validate without contacting external services:

```sh
python scripts/validate_measure_pilot.py --package /path/to/pilot-package
```

The validator refuses missing metadata and unresolved Measure → Library
dependencies. It reports when rights review has not been recorded. It does not
claim CMS certification or validate clinical correctness by itself.
