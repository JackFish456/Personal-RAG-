import json
import unittest
from pathlib import Path

from policy_layer import (
    PolicyError,
    assert_retrieval_allowed,
    load_policy,
    redact_metadata_view,
)
from _helpers import workspace_tempdir


class TestPolicyLayer(unittest.TestCase):
    def test_restricted_requires_role(self) -> None:
        policy = {
            "document_id": "D1",
            "classification": "restricted",
            "redaction_required": False,
            "allowed_roles": ["admin"],
            "audit_note": "test",
        }
        with self.assertRaises(PolicyError):
            assert_retrieval_allowed(policy, ["reader"])

    def test_redaction_masks_summary(self) -> None:
        policy = {
            "document_id": "D1",
            "classification": "internal",
            "redaction_required": True,
            "allowed_roles": ["reader"],
            "audit_note": "test",
        }
        meta = {"document_id": "D1", "summary": "secret text"}
        view = redact_metadata_view(meta, policy)
        self.assertEqual(view["summary"], "[REDACTED]")

    def test_allowed_role_passes(self) -> None:
        policy = {
            "document_id": "D1",
            "classification": "restricted",
            "redaction_required": False,
            "allowed_roles": ["admin", "reader"],
            "audit_note": "test",
        }
        assert_retrieval_allowed(policy, ["reader"])

    def test_roundtrip_file(self) -> None:
        with workspace_tempdir() as tmp:
            p = tmp / "p.json"
            policy = {
                "document_id": "D1",
                "classification": "public",
                "redaction_required": False,
                "allowed_roles": ["any"],
                "audit_note": "x",
            }
            p.write_text(json.dumps(policy), encoding="utf-8")
            loaded = load_policy(p)
            assert_retrieval_allowed(loaded, ["any"])


if __name__ == "__main__":
    unittest.main()
