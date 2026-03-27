# Migration: V1 Draft → V2 Canonical Contract

V2 is the single active contract under `rag_template_v2/`. If you have older drafts or forks, rename fields as follows:

| V1-style (do not use) | V2 canonical |
| ---------------------- | ------------ |
| `domain_keywords` | `technical_keywords` (array of `{ "kw", "score" }`) |
| `confidence` | `extraction_confidence` (0–1, semantic only) |
| `full_text_location` | Not part of semantic extraction; use deterministic chunk metadata (`chunking.py`) |

Arrays in V2 are always JSON arrays, never `null`. System-owned fields (offsets, embeddings, ACL) stay out of `document_metadata_prompt.txt` and live in separate schemas or sidecars.
