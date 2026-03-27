import json
import unittest
from pathlib import Path

from chunking import build_chunk_metadata, token_count, validate_chunk_metadata


ROOT = Path(__file__).resolve().parents[1]
SAMPLES = ROOT / "chunk_samples"


class TestChunking(unittest.TestCase):
    def _load(self, name: str) -> str:
        return (SAMPLES / name).read_text(encoding="utf-8")

    def test_markdown_headings(self) -> None:
        text = self._load("markdown_headings.txt")
        doc_id = "DOC-MD-001"
        meta = build_chunk_metadata(doc_id, text)
        self.assertEqual(meta["document_id"], doc_id)
        validate_chunk_metadata(meta)
        self.assertGreaterEqual(len(meta["sections"]), 2)
        sec_ids = [s["chunk_id"] for s in meta["sections"]]
        self.assertTrue(all(s.startswith("sec-") for s in sec_ids))
        for p in meta["paragraphs"]:
            self.assertTrue(p["chunk_id"].startswith("para-"))
            self.assertIn("sec-", p["parent_chunk_id"])
        for s in meta["sentences"]:
            self.assertTrue(s["sentence_id"].startswith("sent-"))
            self.assertNotEqual(s["sentence_id"], s["parent_chunk_id"])

    def test_allcaps_headings(self) -> None:
        text = self._load("allcaps_headings.txt")
        meta = build_chunk_metadata("DOC-CAPS-001", text)
        validate_chunk_metadata(meta)
        self.assertGreaterEqual(len(meta["sections"]), 2)
        titles = [s["heading_text"] for s in meta["sections"] if s["heading_text"]]
        self.assertTrue(any("SCOPE" in (t or "") for t in titles))

    def test_flat_no_headings(self) -> None:
        text = self._load("flat_no_headings.txt")
        meta = build_chunk_metadata("DOC-FLAT-001", text)
        validate_chunk_metadata(meta)
        self.assertEqual(len(meta["sections"]), 1)
        self.assertIsNone(meta["sections"][0]["heading_level"])

    def test_offsets_cover_text(self) -> None:
        text = self._load("markdown_headings.txt")
        meta = build_chunk_metadata("DOC-OFF-001", text)
        for s in meta["sections"]:
            self.assertLessEqual(s["end_char"], len(text))
            self.assertLessEqual(s["start_char"], s["end_char"])
            self.assertEqual(token_count(text[s["start_char"] : s["end_char"]]), s["token_count"])

    def test_sentence_ids_distinct_from_paragraph_ids(self) -> None:
        text = "One. Two.\n\nThree."
        meta = build_chunk_metadata("DOC-ID-001", text)
        para_ids = {p["chunk_id"] for p in meta["paragraphs"]}
        sent_ids = {s["sentence_id"] for s in meta["sentences"]}
        self.assertTrue(para_ids.isdisjoint(sent_ids))


if __name__ == "__main__":
    unittest.main()
