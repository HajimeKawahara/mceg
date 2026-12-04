"""Named, deterministic JSON fingerprints of validated record snapshots."""

from copy import deepcopy
from hashlib import sha256
import json


DEFAULT_PROFILE = "mceg-json-v1"
DIGEST_PROFILES = (DEFAULT_PROFILE, "pydantic-2.7.3")


def validate_profile(profile: str) -> str:
    """Reject unknown profiles instead of trying alternate representations."""
    if profile not in DIGEST_PROFILES:
        raise ValueError(f"Unknown digest profile: {profile}")
    return profile


def canonical_digest(value) -> str:
    """Hash JSON values with sorted keys, explicit defaults and finite numbers."""
    data = json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=True, allow_nan=False)
    return sha256(data.encode("utf-8")).hexdigest()


def basis_digest(records: list[dict], profile: str = DEFAULT_PROFILE) -> str:
    """Keep legacy Context.settings serialization explicit and narrowly scoped."""
    validate_profile(profile)
    if profile == "pydantic-2.7.3":
        records = deepcopy(records)
        for entry in records:
            record = entry["record"]
            contexts = ([record] if entry["kind"] == "context" else
                        record["samples"] if entry["kind"] == "condition" and record["kind"] == "samples" else [])
            for context in contexts:
                settings = context["settings"]
                for key, value in settings.items():
                    if type(value) is bool:
                        settings[key] = float(value)
    return canonical_digest(records)
