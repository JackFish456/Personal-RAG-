"""Classification, ACL, redaction, and audit — separate from semantic extraction JSON."""

from __future__ import annotations

import argparse
import json
from copy import deepcopy
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parent
POLICY_SCHEMA_PATH = ROOT / "document_policy.schema.json"


class PolicyError(Exception):
    pass


def load_policy(path: Path) -> dict[str, Any]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise PolicyError("policy file must be a JSON object")
    return data


def validate_policy_shape(policy: dict[str, Any]) -> None:
    schema = json.loads(POLICY_SCHEMA_PATH.read_text(encoding="utf-8"))
    required = schema["required"]
    props = schema["properties"]
    for key in required:
        if key not in policy:
            raise PolicyError(f"policy missing field: {key}")
    extra = set(policy) - set(props)
    if extra:
        raise PolicyError(f"policy unexpected fields: {sorted(extra)}")


def assert_retrieval_allowed(policy: dict[str, Any], user_roles: list[str]) -> None:
    """Enforce ACL at retrieval time."""
    validate_policy_shape(policy)
    allowed = set(policy["allowed_roles"])
    if not allowed:
        raise PolicyError("policy has empty allowed_roles")
    if policy["classification"] == "public":
        return
    if not set(user_roles) & allowed:
        raise PolicyError("retrieval denied: user lacks allowed role")


def redact_metadata_view(document_metadata: dict[str, Any], policy: dict[str, Any]) -> dict[str, Any]:
    """Return a copy safe for display; redacts summary when required."""
    validate_policy_shape(policy)
    out = deepcopy(document_metadata)
    if policy.get("redaction_required"):
        out["summary"] = "[REDACTED]"
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description="Policy helpers (load/validate only).")
    parser.add_argument("--policy-json", required=True)
    args = parser.parse_args()
    p = load_policy(Path(args.policy_json))
    validate_policy_shape(p)
    print("POLICY_OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
