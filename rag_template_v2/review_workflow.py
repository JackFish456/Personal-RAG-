"""File-based human review queue: separate from canonical extraction JSON."""

from __future__ import annotations

import argparse
import calendar
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from validate_metadata import ValidationError, load_json, validate_document_metadata, validate_schema_shape

ROOT = Path(__file__).resolve().parent
SCHEMA_PATH = ROOT / "document_metadata.schema.json"
VOCAB_PATH = ROOT / "controlled_vocabularies.json"
REVIEW_VERSION = "v1"


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _review_root(base: Path | None) -> Path:
    return base if base is not None else ROOT / "reviews"


def enqueue_from_run(
    run_dir: Path,
    *,
    confidence_threshold: float,
    review_root: Path | None = None,
) -> Path:
    """Create a review record; flags low confidence or invalid metadata."""
    meta_path = run_dir / "metadata.validated.json"
    validation_status = "ok"
    extraction_confidence = 0.0
    doc: dict[str, Any] | None = None

    if meta_path.exists():
        try:
            doc = load_json(meta_path)
            if not isinstance(doc, dict):
                raise ValidationError("metadata must be object")
            schema = load_json(SCHEMA_PATH)
            vocab = load_json(VOCAB_PATH)
            validate_schema_shape(doc, schema)
            validate_document_metadata(doc, vocab)
            c = doc.get("extraction_confidence")
            extraction_confidence = float(c) if isinstance(c, (int, float)) else 0.0
        except (ValidationError, json.JSONDecodeError, KeyError, TypeError, ValueError):
            validation_status = "invalid"
            extraction_confidence = 0.0
            doc = None
    else:
        validation_status = "invalid"

    needs_review = validation_status != "ok" or extraction_confidence < confidence_threshold

    document_id = str(doc["document_id"]) if doc else run_dir.name

    pending = _review_root(review_root) / "pending"
    pending.mkdir(parents=True, exist_ok=True)
    safe_id = re.sub(r"[^A-Za-z0-9._-]+", "_", document_id).strip("_") or "document"
    record_path = pending / f"{safe_id}.review.json"

    meta_ref: str | None = str(meta_path.resolve()) if meta_path.exists() else None

    record: dict[str, Any] = {
        "document_id": document_id,
        "run_dir": str(run_dir.resolve()),
        "validation_status": validation_status,
        "extraction_confidence": extraction_confidence,
        "needs_review": needs_review,
        "review_status": "pending",
        "machine_metadata_path": meta_ref,
        "reviewer_decision": None,
        "corrected_fields": None,
        "reviewed_at_utc": None,
        "created_at_utc": _utc_now(),
        "review_schema_version": REVIEW_VERSION,
    }

    record_path.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    return record_path


def complete_review(
    record_path: Path,
    *,
    decision: str,
    corrected_fields: dict[str, Any] | None,
    review_root: Path | None = None,
) -> Path:
    if decision not in {"approved", "corrected", "rejected"}:
        raise ValueError("decision must be approved | corrected | rejected")

    record = load_json(record_path)
    if not isinstance(record, dict):
        raise ValidationError("review record must be an object")

    record["reviewer_decision"] = decision
    record["corrected_fields"] = corrected_fields
    record["reviewed_at_utc"] = _utc_now()
    record["review_status"] = "complete"

    archive = _review_root(review_root) / "archive"
    archive.mkdir(parents=True, exist_ok=True)
    dest = archive / record_path.name
    record_path.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    try:
        record_path.replace(dest)
    except PermissionError:
        # Some synced filesystems can deny deletes/moves even after the write succeeds.
        dest.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
        try:
            record_path.unlink()
        except PermissionError:
            pass

    return dest


def monthly_vocab_report(year: int, month: int, *, review_root: Path | None = None) -> dict[str, Any]:
    """Suggest controlled vocabulary updates from reviewed corrections in a calendar month."""
    archive = _review_root(review_root) / "archive"
    vocab = load_json(VOCAB_PATH)
    allowed_doc_types = set(vocab.get("doc_types", []))
    allowed_plant = set(vocab.get("plant_types", []))
    allowed_reg = set(vocab.get("regulatory_categories", []))

    new_doc_types: set[str] = set()
    new_plant_types: set[str] = set()
    new_reg: set[str] = set()
    new_keywords: set[str] = set()

    if not archive.exists():
        return {
            "period": f"{year:04d}-{month:02d}",
            "reviewed_files": 0,
            "suggested_additions": {
                "doc_types": [],
                "plant_types": [],
                "regulatory_categories": [],
                "technical_keyword_terms": [],
            },
        }

    start = datetime(year, month, 1, tzinfo=timezone.utc)
    last_day = calendar.monthrange(year, month)[1]
    end = datetime(year, month, last_day, 23, 59, 59, tzinfo=timezone.utc)

    reviewed_files = 0
    for path in sorted(archive.glob("*.review.json")):
        data = load_json(path)
        if not isinstance(data, dict):
            continue
        ts = data.get("reviewed_at_utc")
        if not ts:
            continue
        try:
            dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
        except ValueError:
            continue
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        if not (start <= dt <= end):
            continue
        reviewed_files += 1
        corrections = data.get("corrected_fields")
        if not isinstance(corrections, dict):
            continue

        dt_val = corrections.get("doc_type")
        if isinstance(dt_val, str) and dt_val not in allowed_doc_types:
            new_doc_types.add(dt_val)

        pt_val = corrections.get("plant_type")
        if isinstance(pt_val, str) and pt_val not in allowed_plant:
            new_plant_types.add(pt_val)

        for r in corrections.get("regulatory_categories", []) or []:
            if isinstance(r, str) and r not in allowed_reg:
                new_reg.add(r)

        for item in corrections.get("technical_keywords", []) or []:
            if isinstance(item, dict) and "kw" in item:
                kw = str(item["kw"]).strip()
                if kw:
                    new_keywords.add(kw)

    return {
        "period": f"{year:04d}-{month:02d}",
        "reviewed_files": reviewed_files,
        "suggested_additions": {
            "doc_types": sorted(new_doc_types),
            "plant_types": sorted(new_plant_types),
            "regulatory_categories": sorted(new_reg),
            "technical_keyword_terms": sorted(new_keywords),
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Human review queue (file-based).")
    sub = parser.add_subparsers(dest="cmd", required=True)

    enq = sub.add_parser("enqueue", help="Create a review record from a completed run directory.")
    enq.add_argument("--run-dir", required=True)
    enq.add_argument("--threshold", type=float, default=0.85)
    enq.add_argument("--review-root")

    fin = sub.add_parser("complete", help="Mark a pending review complete and move to archive.")
    fin.add_argument("--record-file", required=True)
    fin.add_argument("--decision", required=True, choices=["approved", "corrected", "rejected"])
    fin.add_argument("--corrected-json", help="JSON object of corrected fields (for corrected decision)")
    fin.add_argument("--review-root")

    rep = sub.add_parser("report-vocab", help="Monthly diff-style report for vocabulary suggestions.")
    rep.add_argument("--year", type=int, required=True)
    rep.add_argument("--month", type=int, required=True, choices=range(1, 13))
    rep.add_argument("--review-root")

    args = parser.parse_args()

    rroot = Path(args.review_root).resolve() if getattr(args, "review_root", None) else None

    if args.cmd == "enqueue":
        path = enqueue_from_run(
            Path(args.run_dir).resolve(),
            confidence_threshold=args.threshold,
            review_root=rroot,
        )
        print(f"REVIEW_RECORD: {path}")
        return 0

    if args.cmd == "complete":
        corrected = None
        if args.corrected_json:
            corrected = json.loads(Path(args.corrected_json).read_text(encoding="utf-8"))
            if not isinstance(corrected, dict):
                print("ERROR: corrected JSON must be an object")
                return 2
        dest = complete_review(
            Path(args.record_file).resolve(),
            decision=args.decision,
            corrected_fields=corrected,
            review_root=rroot,
        )
        print(f"REVIEW_ARCHIVED: {dest}")
        return 0

    if args.cmd == "report-vocab":
        report = monthly_vocab_report(args.year, args.month, review_root=rroot)
        print(json.dumps(report, indent=2))
        return 0

    return 2


if __name__ == "__main__":
    raise SystemExit(main())
