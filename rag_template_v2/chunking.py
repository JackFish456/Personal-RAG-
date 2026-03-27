"""Deterministic section, paragraph, and sentence chunks with stable IDs (code-owned; no model offsets)."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parent
CHUNK_SCHEMA_PATH = ROOT / "chunk_metadata.schema.json"


def _slug(document_id: str) -> str:
    s = "".join(ch if ch.isalnum() else "-" for ch in document_id.strip()).strip("-").lower()
    return s[:80] if s else "doc"


def token_count(text: str) -> int:
    """Deterministic proxy: whitespace-separated tokens (not model tokenizer)."""
    return len(re.findall(r"\S+", text))


def _is_markdown_heading(line: str) -> tuple[int, str] | None:
    m = re.match(r"^(#{1,6})\s+(.+?)\s*$", line)
    if not m:
        return None
    level = len(m.group(1))
    title = m.group(2).strip()
    return level, title


def _is_allcaps_heading(line: str) -> str | None:
    stripped = line.strip()
    letters = [c for c in stripped if c.isalpha()]
    if len(letters) < 3:
        return None
    if any(c.islower() for c in stripped):
        return None
    return stripped


@dataclass(frozen=True)
class _SectionSpan:
    start_char: int
    end_char: int
    heading_level: int | None
    heading_text: str | None


def _find_section_spans(text: str) -> list[_SectionSpan]:
    """Split document into section spans using markdown headings, ALL CAPS lines, or a single body section."""
    lines = text.splitlines(keepends=True)
    headings: list[tuple[int, int, int | None, str | None]] = []
    pos = 0
    for line in lines:
        line_start = pos
        line_end = pos + len(line)
        stripped = line.strip()
        level_title = _is_markdown_heading(stripped) if stripped else None
        if level_title:
            headings.append((line_start, line_end, level_title[0], level_title[1]))
        else:
            caps = _is_allcaps_heading(stripped)
            if caps:
                headings.append((line_start, line_end, 1, caps))
        pos = line_end

    if not headings:
        return [_SectionSpan(0, len(text), None, None)]

    spans: list[_SectionSpan] = []
    for i, (hs, he, hl, ht) in enumerate(headings):
        body_start = he
        body_end = headings[i + 1][0] if i + 1 < len(headings) else len(text)
        sec_start = hs
        sec_end = max(body_end, he)
        spans.append(_SectionSpan(sec_start, sec_end, hl, ht))
    return spans


def _paragraph_spans(section_text: str, base_offset: int) -> list[tuple[int, int]]:
    parts = re.split(r"\n\s*\n+", section_text)
    spans: list[tuple[int, int]] = []
    search_from = 0
    for part in parts:
        if not part.strip():
            search_from += len(part)
            continue
        idx = section_text.find(part, search_from)
        if idx < 0:
            idx = section_text.find(part.strip(), search_from)
        if idx < 0:
            continue
        start = base_offset + idx
        end = start + len(part)
        spans.append((start, end))
        search_from = idx + len(part)
    if not spans and section_text.strip():
        spans.append((base_offset, base_offset + len(section_text)))
    return spans


_SENT_SPLIT = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9\"'(\[])|\n+")


def _sentence_spans(paragraph_text: str, base_offset: int) -> list[tuple[int, int]]:
    if not paragraph_text.strip():
        return []
    chunks = _SENT_SPLIT.split(paragraph_text)
    spans: list[tuple[int, int]] = []
    pos = 0
    for ch in chunks:
        if not ch:
            continue
        idx = paragraph_text.find(ch, pos)
        if idx < 0:
            continue
        start = base_offset + idx
        end = start + len(ch)
        spans.append((start, end))
        pos = idx + len(ch)
    if not spans:
        spans.append((base_offset, base_offset + len(paragraph_text)))
    return spans


def build_chunk_metadata(document_id: str, text: str) -> dict[str, Any]:
    """Produce deterministic chunk metadata for full document text."""
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    slug = _slug(document_id)
    section_spans = _find_section_spans(text)

    sections: list[dict[str, Any]] = []
    paragraphs: list[dict[str, Any]] = []
    sentences: list[dict[str, Any]] = []

    for si, span in enumerate(section_spans):
        sec_id = f"sec-{slug}-{si}"
        sec_ancestry: list[str] = []
        sections.append(
            {
                "chunk_id": sec_id,
                "parent_chunk_id": None,
                "ancestry": sec_ancestry,
                "start_char": span.start_char,
                "end_char": span.end_char,
                "token_count": token_count(text[span.start_char : span.end_char]),
                "heading_level": span.heading_level,
                "heading_text": span.heading_text,
            }
        )

        sec_slice = text[span.start_char : span.end_char]
        para_spans = _paragraph_spans(sec_slice, span.start_char)
        for pi, (ps, pe) in enumerate(para_spans):
            para_id = f"para-{slug}-{si}-{pi}"
            para_ancestry = sec_ancestry + [sec_id]
            paragraphs.append(
                {
                    "chunk_id": para_id,
                    "parent_chunk_id": sec_id,
                    "ancestry": para_ancestry,
                    "start_char": ps,
                    "end_char": pe,
                    "token_count": token_count(text[ps:pe]),
                }
            )
            para_text = text[ps:pe]
            for ti, (ss, se) in enumerate(_sentence_spans(para_text, ps)):
                sent_id = f"sent-{slug}-{si}-{pi}-{ti}"
                sent_ancestry = para_ancestry + [para_id]
                sentences.append(
                    {
                        "sentence_id": sent_id,
                        "parent_chunk_id": para_id,
                        "ancestry": sent_ancestry,
                        "start_char": ss,
                        "end_char": se,
                        "token_count": token_count(text[ss:se]),
                    }
                )

    return {
        "document_id": document_id,
        "source_text_sha256": digest,
        "sections": sections,
        "paragraphs": paragraphs,
        "sentences": sentences,
    }


def validate_chunk_metadata(payload: dict[str, Any]) -> None:
    schema = json.loads(CHUNK_SCHEMA_PATH.read_text(encoding="utf-8"))
    # Minimal structural check: required keys and defs (avoid full jsonschema dependency).
    required = schema["required"]
    for key in required:
        if key not in payload:
            raise ValueError(f"chunk metadata missing required field: {key}")
    for sec in payload["sections"]:
        if sec.get("parent_chunk_id") is not None:
            raise ValueError("section parent_chunk_id must be null")
    for para in payload["paragraphs"]:
        if "para-" not in para.get("chunk_id", ""):
            raise ValueError("paragraph chunk_id must use para- prefix")
    for sent in payload["sentences"]:
        if "sent-" not in sent.get("sentence_id", ""):
            raise ValueError("sentence_id must use sent- prefix")


def main() -> int:
    parser = argparse.ArgumentParser(description="Emit deterministic chunk metadata for a text file.")
    parser.add_argument("--document-id", required=True)
    parser.add_argument("--text-file", required=True)
    parser.add_argument("--output-json", help="Write JSON to this path instead of stdout")
    args = parser.parse_args()

    raw = Path(args.text_file).read_text(encoding="utf-8")
    payload = build_chunk_metadata(args.document_id, raw)
    validate_chunk_metadata(payload)
    out = json.dumps(payload, indent=2)
    if args.output_json:
        Path(args.output_json).write_text(out + "\n", encoding="utf-8")
        print(f"CHUNKS_WRITTEN: {args.output_json}")
    else:
        print(out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
