# Cursor Refinement Prompt

Refine the RAG Template V2 repository so only the useful, active assets remain.

Context:
- The canonical V2 extraction contract lives in `rag_template_v2/document_metadata.schema.json`.
- The canonical vocab lives in `rag_template_v2/controlled_vocabularies.json`.
- The canonical extraction prompt lives in `rag_template_v2/document_metadata_prompt.txt`.
- The local workflow runner lives in `rag_template_v2/run_extraction.py`.

Goal:
- Remove generated clutter and redundant docs.
- Keep the V2 extraction flow clean and obvious.
- Preserve only files that are actively used by the runner, validator, README, or golden sample.

Tasks:
1. Delete generated output folders under `rag_template_v2/outputs`.
2. Delete bytecode caches under `rag_template_v2/__pycache__`.
3. Remove any redundant planning docs that are no longer needed.
4. Update `rag_template_v2/README.md` so it only points to the files that still matter.
5. Verify that `prepare`, `interactive`, `ingest`, `latest`, and validation still work after cleanup.

Constraints:
- Do not touch the canonical V2 schema, vocab, prompt, runner, validator, or golden sample unless a reference needs to be updated.
- Do not reintroduce V1 files.
- Keep the repo focused on the working V2 path rather than an aspirational roadmap.

Expected outcome:
- One clean V2 workflow.
- No generated artifacts checked in.
- No stale docs that confuse the path forward.

## How To Run In Cursor

Use this prompt as a cleanup pass after the implementation prompts. Ask Cursor to delete the stale files, update references, and then verify the runner still passes the golden sample.
