# Cursor Prompts V2

Use these prompts one at a time in Cursor. Treat `/rag_template_v2` as the single source of truth and avoid reintroducing V1 files, duplicate schemas, or generated artifacts.

## Recommended Order

1. Model runner integration
2. Deterministic chunking
3. Embeddings and reranker features
4. Human review workflow
5. Security and policy layer
6. Repo cleanup and migration hardening

## Prompt 1: Model Runner Integration

```text
Implement a local metadata extraction runner for the RAG Template V2 in /rag_template_v2.

Context:
- The canonical schema is rag_template_v2/document_metadata.schema.json.
- The canonical vocab file is rag_template_v2/controlled_vocabularies.json.
- The canonical extraction prompt is rag_template_v2/document_metadata_prompt.txt.
- The existing local runner is file-based and lives in rag_template_v2/run_extraction.py.

Goal:
- Add a pluggable model client interface so the runner can call a real model instead of stopping at prompt generation.
- Preserve the current prepare/interactive/ingest workflow as a fallback.

Requirements:
- Keep prompt rendering deterministic.
- Store prompt, raw response, validated JSON, and run manifest together.
- Support a local adapter interface so transport can be swapped later.
- Automatically validate JSON against the V2 contract after the model returns.
- Fail loudly on invalid JSON or schema violations.

Constraints:
- Do not rename any V2 field names.
- Do not put system-owned fields back into the extraction prompt.
- Keep the V2 schema, prompt, and vocab as the source of truth.
```

## Prompt 2: Deterministic Chunking

```text
Implement a deterministic chunking pipeline for the RAG Template V2.

Goal:
- Add code-owned section, paragraph, and sentence chunk generation with stable IDs and hierarchy metadata.

Requirements:
- Create stable IDs for sections, paragraphs, and sentences.
- Record parent links, ancestry, character offsets, and token counts.
- Keep semantic extraction separate from deterministic chunk metadata.
- Add tests for at least 3 sample documents with different heading quality.
- Keep sentence IDs separate from paragraph chunk IDs.

Constraints:
- Do not ask the model to invent offsets, token counts, or hierarchy fields.
- Do not overload chunk_id with sentence IDs.
- Reuse the V2 document metadata contract instead of duplicating field definitions.
```

## Prompt 3: Embeddings And Reranker Features

```text
Implement embedding and reranker feature generation for the RAG Template V2.

Goal:
- Add a separate pipeline stage for retrieval features after metadata validation succeeds.

Requirements:
- Store embeddings outside the semantic extraction JSON.
- Compute metadata_match_score, lexical scores, and rule_boost in code.
- Define a retrieval-feature schema that is separate from the document metadata schema.
- Add tests for project match, PID match, and equipment tag match.

Constraints:
- Do not ask the extraction model to compute embeddings, cosine scores, or reranker math.
- Do not mix extraction_confidence with retrieval relevance.
- Keep naming consistent across schema, code, and docs.
```

## Prompt 4: Human Review Workflow

```text
Implement a lightweight human-review workflow for the RAG Template V2.

Goal:
- Route low-confidence or invalid records into a simple review queue.

Requirements:
- Flag records below a configurable extraction_confidence threshold.
- Save machine output, validation status, and review status together.
- Track reviewer decision, corrected fields, and review timestamp.
- Produce a simple monthly diff report suggesting controlled vocabulary updates.

Constraints:
- Keep the first version file-based and local.
- Do not pollute the canonical extraction schema with review-only fields unless they are clearly separated.
```

## Prompt 5: Security And Policy Layer

```text
Implement a security and policy layer around the RAG Template V2.

Goal:
- Add classification, redaction, ACL, and audit controls without mixing them into semantic extraction.

Requirements:
- Create a separate policy schema or storage layer.
- Enforce policy checks at retrieval time.
- Add tests for restricted documents and redaction-required documents.

Constraints:
- Do not add policy-owned fields back into the semantic extraction prompt.
- Do not duplicate fields already owned by the V2 extraction contract.
```

## Prompt 6: Cleanup And Migration Hardening

```text
Refactor the repository so the V2 files under /rag_template_v2 are the single source of truth.

Goal:
- Remove the last traces of V1 naming drift and duplicate active assets.

Requirements:
- Update any code or docs still referencing domain_keywords, confidence, or full_text_location to use V2 names.
- Remove duplicate prompt and schema files once migration is complete.
- Add a short migration note from V1 to V2.
- Add regression tests that fail if V1 field names reappear in active code paths.

Constraints:
- Preserve the intent of the original draft in docs or git history, but do not keep duplicate active copies in the workspace.

## How To Run In Cursor

Use one prompt block per agent session. Start with Prompt 1, then only move to the next prompt after the previous task is verified. Do not batch multiple prompt blocks into one Cursor request.
```
