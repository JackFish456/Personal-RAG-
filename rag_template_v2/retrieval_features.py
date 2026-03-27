"""Code-owned retrieval features: scores are separate from extraction_confidence; embeddings use optional sidecars."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parent
RETRIEVAL_SCHEMA_PATH = ROOT / "retrieval_features.schema.json"

RETRIEVAL_VERSION = "v1"


def _norm_tokens(text: str) -> list[str]:
    return [t.lower() for t in re.findall(r"[A-Za-z0-9][A-Za-z0-9+\-_.]*", text)]


def _metadata_corpus(doc: dict[str, Any]) -> str:
    parts: list[str] = [
        doc.get("title", ""),
        doc.get("summary", ""),
        doc.get("plant_name", ""),
        doc.get("project_id", ""),
        doc.get("region") or "",
    ]
    for kw in doc.get("technical_keywords", []):
        if isinstance(kw, dict) and "kw" in kw:
            parts.append(str(kw["kw"]))
    for pid in doc.get("pid_refs", []):
        parts.append(str(pid))
    for tag in doc.get("equipment_tags", []):
        parts.append(str(tag))
    return " ".join(parts)


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a and not b:
        return 0.0
    inter = len(a & b)
    union = len(a | b)
    return inter / union if union else 0.0


def compute_lexical_score(document_metadata: dict[str, Any], query: str) -> float:
    q = set(_norm_tokens(query))
    doc_tokens = set(_norm_tokens(_metadata_corpus(document_metadata)))
    return _jaccard(q, doc_tokens)


def compute_metadata_match_score(document_metadata: dict[str, Any], query: str) -> float:
    """Weighted overlap between query terms and salient metadata fields (not embedding-based)."""
    q = _norm_tokens(query)
    if not q:
        return 0.0
    corpus = _metadata_corpus(document_metadata).lower()
    hits = sum(1 for t in q if t and t in corpus)
    return max(0.0, min(1.0, hits / len(q)))


def compute_rule_boost(document_metadata: dict[str, Any], query: str) -> float:
    """Deterministic boosts for project / PID / equipment signals; capped at 1.0."""
    q_raw = query
    q_lower = q_raw.lower()
    boost = 0.0

    pid = str(document_metadata.get("project_id", ""))
    if pid and pid.lower() in q_lower:
        boost += 0.34

    for pref in document_metadata.get("pid_refs", []):
        s = str(pref)
        if s and s.lower() in q_lower:
            boost += 0.33
            break

    for tag in document_metadata.get("equipment_tags", []):
        st = str(tag).strip()
        if st and st.lower() in q_lower:
            boost += 0.33
            break

    return max(0.0, min(1.0, boost))


def build_retrieval_features(
    document_metadata: dict[str, Any],
    query: str,
    *,
    embedding_ref: str | None = None,
) -> dict[str, Any]:
    """Assemble retrieval feature record; does not read or compute neural embeddings."""
    doc_id = document_metadata["document_id"]
    return {
        "document_id": doc_id,
        "metadata_match_score": compute_metadata_match_score(document_metadata, query),
        "lexical_score": compute_lexical_score(document_metadata, query),
        "rule_boost": compute_rule_boost(document_metadata, query),
        "embedding_ref": embedding_ref,
        "retrieval_version": RETRIEVAL_VERSION,
    }


def validate_retrieval_features(payload: dict[str, Any]) -> None:
    required = json.loads(RETRIEVAL_SCHEMA_PATH.read_text(encoding="utf-8"))["required"]
    for key in required:
        if key not in payload:
            raise ValueError(f"retrieval features missing: {key}")
    for field in ("metadata_match_score", "lexical_score", "rule_boost"):
        v = payload[field]
        if not isinstance(v, (int, float)) or not (0 <= float(v) <= 1):
            raise ValueError(f"{field} must be numeric in [0,1]")


def write_embedding_sidecar(path: Path, document_id: str, model: str, vector: list[float]) -> None:
    payload = {
        "document_id": document_id,
        "model": model,
        "dimensions": len(vector),
        "vector": vector,
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description="Compute retrieval features from validated metadata + query.")
    parser.add_argument("--metadata-json", required=True, help="Path to validated document metadata JSON")
    parser.add_argument("--query", required=True)
    parser.add_argument("--embedding-ref", help="Optional path/URI recorded in retrieval features only")
    parser.add_argument("--output-json", help="Write retrieval features JSON to this path")
    args = parser.parse_args()

    doc = json.loads(Path(args.metadata_json).read_text(encoding="utf-8"))
    feats = build_retrieval_features(doc, args.query, embedding_ref=args.embedding_ref)
    validate_retrieval_features(feats)
    out = json.dumps(feats, indent=2)
    if args.output_json:
        Path(args.output_json).write_text(out + "\n", encoding="utf-8")
        print(f"RETRIEVAL_FEATURES_WRITTEN: {args.output_json}")
    else:
        print(out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
