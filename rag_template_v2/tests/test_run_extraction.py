import json
import sys
import unittest
from pathlib import Path
from unittest import mock

import run_extraction
from _helpers import workspace_tempdir


ROOT = Path(__file__).resolve().parents[1]
GOLDEN_TEXT = ROOT / "golden_samples" / "sample_document.txt"
GOLDEN_JSON = ROOT / "golden_samples" / "sample_document.expected.json"


class _StubClient:
    def __init__(self, response_text: str) -> None:
        self._response_text = response_text

    def complete(self, prompt: str) -> str:
        self.prompt = prompt
        return self._response_text


class TestRunExtraction(unittest.TestCase):
    def test_extract_run_with_file_like_client_preserves_output_contract(self) -> None:
        with workspace_tempdir() as tmp:
            out_dir = tmp / "run"
            stub = _StubClient(GOLDEN_JSON.read_text(encoding="utf-8"))
            run_dir, validated = run_extraction.extract_run(
                document_id="DOC-KIEW-105778-001",
                source="local://sample_document.txt",
                text_file=GOLDEN_TEXT,
                output_dir=out_dir,
                client=stub,
                adapter_label="file:test",
            )
            self.assertEqual(run_dir, out_dir)
            self.assertTrue(validated.exists())
            manifest = json.loads((run_dir / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest["model_adapter"], "file:test")
            self.assertEqual(manifest["extraction_mode"], "model")

    def test_extract_command_records_openai_adapter_with_mocked_client(self) -> None:
        with workspace_tempdir() as tmp:
            run_dir = tmp / "run"
            stub = _StubClient(GOLDEN_JSON.read_text(encoding="utf-8"))
            argv = [
                "run_extraction.py",
                "extract",
                "--document-id",
                "DOC-KIEW-105778-001",
                "--source",
                "local://sample_document.txt",
                "--text-file",
                str(GOLDEN_TEXT),
                "--output-dir",
                str(run_dir),
                "--adapter",
                "openai:gpt-5",
            ]
            with mock.patch.object(sys, "argv", argv):
                with mock.patch.object(run_extraction, "build_client", return_value=(stub, "openai:gpt-5")):
                    exit_code = run_extraction.main()
            self.assertEqual(exit_code, 0)
            manifest = json.loads((run_dir / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest["model_adapter"], "openai:gpt-5")
            self.assertEqual(manifest["extraction_mode"], "model")


if __name__ == "__main__":
    unittest.main()
