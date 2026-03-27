import json
import unittest
from pathlib import Path

from retrieval_features import (
    build_retrieval_features,
    compute_rule_boost,
    validate_retrieval_features,
)


ROOT = Path(__file__).resolve().parents[1]
GOLDEN = ROOT / "golden_samples" / "sample_document.expected.json"


class TestRetrievalFeatures(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.doc = json.loads(GOLDEN.read_text(encoding="utf-8"))

    def test_project_match_boosts(self) -> None:
        q = "schedule for KIEW-105778 procurement"
        boost = compute_rule_boost(self.doc, q)
        self.assertGreaterEqual(boost, 0.34)

    def test_pid_match_boosts(self) -> None:
        q = "line on PID-EX-0001 cooling"
        boost = compute_rule_boost(self.doc, q)
        self.assertGreaterEqual(boost, 0.33)

    def test_equipment_tag_match_boosts(self) -> None:
        doc = dict(self.doc)
        doc["equipment_tags"] = list(doc.get("equipment_tags", [])) + ["GEN-03"]
        q = "maintenance for GEN-03 generator"
        boost = compute_rule_boost(doc, q)
        self.assertGreaterEqual(boost, 0.33)

    def test_build_and_validate(self) -> None:
        feats = build_retrieval_features(self.doc, "Cumberland generator NPDES", embedding_ref=None)
        validate_retrieval_features(feats)
        self.assertEqual(feats["document_id"], self.doc["document_id"])
        self.assertIn("metadata_match_score", feats)


if __name__ == "__main__":
    unittest.main()
