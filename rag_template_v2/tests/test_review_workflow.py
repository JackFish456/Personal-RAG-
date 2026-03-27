import json
import unittest
from pathlib import Path

from review_workflow import complete_review, enqueue_from_run, monthly_vocab_report
from _helpers import workspace_tempdir


ROOT = Path(__file__).resolve().parents[1]
GOLDEN = ROOT / "golden_samples" / "sample_document.expected.json"


class TestReviewWorkflow(unittest.TestCase):
    def test_enqueue_flags_low_confidence(self) -> None:
        with workspace_tempdir() as t:
            run_dir = t / "run1"
            run_dir.mkdir()
            low = json.loads(GOLDEN.read_text(encoding="utf-8"))
            low["extraction_confidence"] = 0.1
            (run_dir / "metadata.validated.json").write_text(json.dumps(low), encoding="utf-8")
            rr = t / "reviews"
            path = enqueue_from_run(run_dir, confidence_threshold=0.85, review_root=rr)
            self.assertTrue(path.exists())
            data = json.loads(path.read_text(encoding="utf-8"))
            self.assertTrue(data["needs_review"])

    def test_monthly_report_collects_suggestions(self) -> None:
        with workspace_tempdir() as t:
            archive = t / "reviews" / "archive"
            archive.mkdir(parents=True)
            rec = {
                "reviewed_at_utc": "2026-03-15T12:00:00+00:00",
                "corrected_fields": {
                    "doc_type": "new_doc_type_x",
                    "technical_keywords": [{"kw": "fresh-term", "score": 0.5}],
                },
            }
            (archive / "sample.review.json").write_text(json.dumps(rec), encoding="utf-8")
            report = monthly_vocab_report(2026, 3, review_root=t / "reviews")
            self.assertEqual(report["reviewed_files"], 1)
            self.assertIn("new_doc_type_x", report["suggested_additions"]["doc_types"])
            self.assertIn("fresh-term", report["suggested_additions"]["technical_keyword_terms"])

    def test_complete_moves_to_archive(self) -> None:
        with workspace_tempdir() as t:
            pending = t / "reviews" / "pending"
            pending.mkdir(parents=True)
            rec_path = pending / "x.review.json"
            rec_path.write_text(
                json.dumps(
                    {
                        "document_id": "D1",
                        "run_dir": str(t),
                        "validation_status": "ok",
                        "extraction_confidence": 1.0,
                        "needs_review": True,
                        "review_status": "pending",
                        "machine_metadata_path": None,
                        "created_at_utc": "2026-01-01T00:00:00+00:00",
                    }
                ),
                encoding="utf-8",
            )
            dest = complete_review(rec_path, decision="approved", corrected_fields=None, review_root=t / "reviews")
            self.assertTrue(dest.exists())
            if rec_path.exists():
                pending_copy = json.loads(rec_path.read_text(encoding="utf-8"))
                self.assertEqual(pending_copy["review_status"], "complete")
            archived = json.loads(dest.read_text(encoding="utf-8"))
            self.assertEqual(archived["review_status"], "complete")


if __name__ == "__main__":
    unittest.main()
