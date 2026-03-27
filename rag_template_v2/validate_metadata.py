import json
import re
import sys
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parent
SCHEMA_PATH = ROOT / "document_metadata.schema.json"
VOCAB_PATH = ROOT / "controlled_vocabularies.json"


class ValidationError(Exception):
    pass


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def expect(condition: bool, message: str) -> None:
    if not condition:
        raise ValidationError(message)


def expect_type(value: Any, expected: type | tuple[type, ...], field: str) -> None:
    expect(isinstance(value, expected), f"{field}: expected {expected}, got {type(value)}")


def validate_schema_shape(data: dict[str, Any], schema: dict[str, Any]) -> None:
    required = schema["required"]
    properties = schema["properties"]

    for key in required:
        expect(key in data, f"missing required field: {key}")

    extra_keys = set(data) - set(properties)
    expect(not extra_keys, f"unexpected fields: {sorted(extra_keys)}")


def validate_document_metadata(data: dict[str, Any], vocab: dict[str, Any]) -> None:
    expect_type(data, dict, "root")

    expect_type(data["document_id"], str, "document_id")
    expect(data["document_id"].strip() != "", "document_id cannot be empty")

    expect_type(data["title"], str, "title")
    expect(data["title"].strip() != "", "title cannot be empty")
    expect(len(data["title"]) <= 256, "title exceeds 256 characters")

    expect_type(data["authors"], list, "authors")
    for author in data["authors"]:
        expect_type(author, str, "authors[]")
        expect(author.strip() != "", "authors[] entries cannot be empty")

    publication_date = data["publication_date"]
    expect(
        publication_date is None or re.fullmatch(r"\d{4}-\d{2}-\d{2}", publication_date),
        "publication_date must be YYYY-MM-DD or null",
    )

    date_precision = data["date_precision"]
    expect(date_precision in {"day", "month", "year", None}, "invalid date_precision")

    expect(data["doc_type"] in vocab["doc_types"], "invalid doc_type")
    expect(re.fullmatch(r"(?:KIEW|KIEWIT)[-_]?\d{3,7}", data["project_id"]) is not None, "invalid project_id")

    expect_type(data["plant_name"], str, "plant_name")
    expect(data["plant_name"].strip() != "", "plant_name cannot be empty")
    expect(data["plant_type"] in vocab["plant_types"], "invalid plant_type")

    expect(data["region"] is None or isinstance(data["region"], str), "region must be string or null")

    geo = data["geo"]
    if geo is not None:
        expect_type(geo, dict, "geo")
        expect(set(geo.keys()) == {"lat", "lon"}, "geo must contain only lat and lon")
        expect(isinstance(geo["lat"], (int, float)), "geo.lat must be numeric")
        expect(isinstance(geo["lon"], (int, float)), "geo.lon must be numeric")
        expect(-90 <= geo["lat"] <= 90, "geo.lat out of range")
        expect(-180 <= geo["lon"] <= 180, "geo.lon out of range")

    expect(data["contract_phase"] in set(vocab["contract_phases"]) | {None}, "invalid contract_phase")

    expect_type(data["regulatory_categories"], list, "regulatory_categories")
    for category in data["regulatory_categories"]:
        expect(category in vocab["regulatory_categories"], f"invalid regulatory category: {category}")

    expect_type(data["technical_keywords"], list, "technical_keywords")
    expect(len(data["technical_keywords"]) <= 25, "technical_keywords exceeds 25 items")
    for item in data["technical_keywords"]:
        expect_type(item, dict, "technical_keywords[]")
        expect(set(item.keys()) == {"kw", "score"}, "technical_keywords[] must contain only kw and score")
        expect_type(item["kw"], str, "technical_keywords[].kw")
        expect(item["kw"].strip() != "", "technical_keywords[].kw cannot be empty")
        expect(isinstance(item["score"], (int, float)), "technical_keywords[].score must be numeric")
        expect(0 <= item["score"] <= 1, "technical_keywords[].score must be between 0 and 1")

    expect_type(data["pid_refs"], list, "pid_refs")
    for pid in data["pid_refs"]:
        expect_type(pid, str, "pid_refs[]")
        expect(re.fullmatch(r"PID(?:[-_ ][A-Z0-9]+)?[-_ ]?\d{3,6}", pid) is not None, f"invalid pid ref: {pid}")

    expect_type(data["equipment_tags"], list, "equipment_tags")
    for tag in data["equipment_tags"]:
        expect_type(tag, str, "equipment_tags[]")
        expect(tag.strip() != "", "equipment_tags[] entries cannot be empty")

    expect_type(data["standards_references"], list, "standards_references")
    for ref in data["standards_references"]:
        expect_type(ref, str, "standards_references[]")
        expect(ref.strip() != "", "standards_references[] entries cannot be empty")

    expect_type(data["summary"], str, "summary")
    expect(data["summary"].strip() != "", "summary cannot be empty")
    expect(len(data["summary"]) <= 512, "summary exceeds 512 characters")

    confidence = data["extraction_confidence"]
    expect(isinstance(confidence, (int, float)), "extraction_confidence must be numeric")
    expect(0 <= confidence <= 1, "extraction_confidence must be between 0 and 1")


def main() -> int:
    if len(sys.argv) > 2:
        print("Usage: python validate_metadata.py [path-to-json]")
        return 2

    target = Path(sys.argv[1]) if len(sys.argv) == 2 else ROOT / "golden_samples" / "sample_document.expected.json"

    try:
        schema = load_json(SCHEMA_PATH)
        vocab = load_json(VOCAB_PATH)
        data = load_json(target)
        validate_schema_shape(data, schema)
        validate_document_metadata(data, vocab)
    except FileNotFoundError as exc:
        print(f"VALIDATION_ERROR: file not found: {exc}")
        return 1
    except json.JSONDecodeError as exc:
        print(f"VALIDATION_ERROR: invalid JSON: {exc}")
        return 1
    except ValidationError as exc:
        print(f"VALIDATION_ERROR: {exc}")
        return 1

    print(f"VALIDATION_OK: {target}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
