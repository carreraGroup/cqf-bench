"""Versioned benchmark profile loading and validation."""
from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml


PROFILE_SCHEMA = "cqf-bench-profile-v1"


class ProfileError(ValueError):
    pass


def load(path: Path) -> dict[str, Any]:
    profile = yaml.safe_load(Path(path).read_text()) or {}
    if profile.get("schema") != PROFILE_SCHEMA:
        raise ProfileError(f"unsupported profile schema: {path}")
    for field in ("id", "status", "dataset", "patients", "queries", "workloads"):
        if field not in profile:
            raise ProfileError(f"profile missing {field}: {path}")
    if not isinstance(profile["patients"], int) or profile["patients"] < 1:
        raise ProfileError("profile patients must be a positive integer")
    if not profile["queries"] or not profile["workloads"]:
        raise ProfileError("profile must declare queries and workloads")
    return profile
