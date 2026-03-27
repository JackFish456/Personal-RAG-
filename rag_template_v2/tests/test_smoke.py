"""
Fast integration checks: golden validation, prompt render, file-backed extract.
Run alone: python -m unittest tests.test_smoke
"""

import json
import unittest
from pathlib import Path

from build_document_prompt import render_prompt
from model_client import FileResponseClient, build_client
from run_extraction import extract_run
from validate_metadata import load_json, validate_document_metadata, validate_schema_shape

from _helpers import workspace_tempdir


ROOT = Path(__file__).resolve().parents[1]
SCHEMA_PATH = ROOT / "document_metadata.schema.json"
VOCAB_PATH = ROOT / "controlled_vocabularies.json"
GOLDEN_TEXT = ROOT / "golden_samples" / "sample_document.txt"
GOLDEN_JSON = ROOT / "golden_samples" / "sample_document.expected.json"
DOC_ID = "DOC-KIEW-105778-001"
SOURCE = "local://sample_document.txt"


class TestSmoke(unittest.TestCase):
    def test_golden_metadata_validates(self) -> None:
        schema = load_json(SCHEMA_PATH)
        vocab = load_json(VOCAB_PATH)
        data = load_json(GOLDEN_JSON)
        validate_schema_shape(data, schema)
        validate_document_metadata(data, vocab)

    def test_prompt_renders_and_mentions_document(self) -> None:
        text = GOLDEN_TEXT.read_text(encoding="utf-8")
        prompt = render_prompt(document_id=DOC_ID, source=SOURCE, text=text)
        self.assertIn(DOC_ID, prompt)
        self.assertGreater(len(prompt), 200)

    def test_file_adapter_round_trip(self) -> None:
        client, _ = build_client(f"file:{GOLDEN_JSON}")
        self.assertIsInstance(client, FileResponseClient)
        raw = client.complete("ignored")
        payload = json.loads(raw.strip())
        self.assertEqual(payload.get("document_id"), DOC_ID)

    def test_extract_run_with_golden_response(self) -> None:
        with workspace_tempdir() as tmp:
            out = tmp / "smoke_run"
            client = FileResponseClient(GOLDEN_JSON)
            run_dir, validated = extract_run(
                document_id=DOC_ID,
                source=SOURCE,
                text_file=GOLDEN_TEXT,
                output_dir=out,
                client=client,
                adapter_label="file:smoke",
            )
            self.assertEqual(run_dir, out)
            self.assertTrue(validated.is_file())
            got = json.loads(validated.read_text(encoding="utf-8"))
            self.assertEqual(got.get("document_id"), DOC_ID)


if __name__ == "__main__":
    unittest.main()
