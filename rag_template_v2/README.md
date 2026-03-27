# RAG Template V2

Document-level **metadata extraction** with a single JSON contract, shared vocab, one prompt template, and a local validator. Embeddings are out of scope here (use `embedding_sidecar.schema.json` if you store vectors).

Field renames from older drafts: `MIGRATION_V1_TO_V2.md`.

## Setup

```powershell
pip install -r requirements.txt
```

Copy `rag_template_v2/.env.example` to `rag_template_v2/.env` or the repo root as `.env`. Set `OPENAI_API_KEY` only if you use `openai:…` adapters; shell exports override `.env`.

## Commands

Paths assume repo root; adjust if you run from `rag_template_v2/`.

| Action | Command |
|--------|---------|
| Render prompt | `python rag_template_v2/build_document_prompt.py --document-id DOC-KIEW-105778-001 --source local://sample_document.txt --text-file rag_template_v2/golden_samples/sample_document.txt` |
| Prepare run folder | `python rag_template_v2/run_extraction.py prepare --document-id DOC-KIEW-105778-001 --source local://sample_document.txt --text-file rag_template_v2/golden_samples/sample_document.txt` |
| Interactive paste | `python rag_template_v2/run_extraction.py interactive …` (same flags as prepare) |
| Ingest saved response | `python rag_template_v2/run_extraction.py ingest --run-dir rag_template_v2/outputs/<run> --response-file response.json` |
| Extract with `file:` / `ollama:` / `openai:` | `python rag_template_v2/run_extraction.py extract … --adapter "file:rag_template_v2/golden_samples/sample_document.expected.json"` |
| Latest run | `python rag_template_v2/run_extraction.py latest --print-prompt` |
| Validate JSON | `python rag_template_v2/validate_metadata.py rag_template_v2/golden_samples/sample_document.expected.json` |
| Retrieval features | `python rag_template_v2/run_extraction.py retrieval --run-dir rag_template_v2/outputs/<run> --query "…"` |
| Review CLI | `python rag_template_v2/review_workflow.py enqueue …` / `report-vocab …` |
| Chunks | `python rag_template_v2/chunking.py --document-id DOC-1 --text-file rag_template_v2/golden_samples/sample_document.txt --output-json chunks.json` |

Adapters: `file:<path>` (replay), `ollama:<model>` (`--ollama-url` optional), `openai:<model>` (needs key in env or `.env`).

## Tests

```powershell
cd rag_template_v2
python -m unittest discover -s tests
```

Smoke only:

```powershell
python -m unittest tests.test_smoke
```

## Layout

| Path | Role |
|------|------|
| `document_metadata.schema.json` | V2 schema |
| `controlled_vocabularies.json` | Vocab |
| `document_metadata_prompt.txt` | Prompt template |
| `build_document_prompt.py` | Renders prompts |
| `model_client.py` | `file:` / `ollama:` / `openai:` clients |
| `run_extraction.py` | prepare / ingest / interactive / extract / retrieval |
| `validate_metadata.py` | Validator |
| `chunking.py`, `chunk_metadata.schema.json` | Deterministic chunks |
| `retrieval_features.py`, `retrieval_features.schema.json` | Retrieval scores |
| `review_workflow.py`, `policy_layer.py` | Review queue & policy |
| `golden_samples/` | Sample input + expected JSON |
| `outputs/` | Local runs (gitignored) |

Do not commit `outputs/`.
