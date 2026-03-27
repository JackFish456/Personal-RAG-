import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from build_document_prompt import render_prompt
from model_client import ExtractionModelClient, build_client
from policy_layer import PolicyError, assert_retrieval_allowed, load_policy, validate_policy_shape
from retrieval_features import build_retrieval_features, validate_retrieval_features
from validate_metadata import (
    SCHEMA_PATH,
    VOCAB_PATH,
    ValidationError,
    load_json,
    validate_document_metadata,
    validate_schema_shape,
)


ROOT = Path(__file__).resolve().parent
OUTPUTS_DIR = ROOT / "outputs"


def utc_stamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def sanitize_document_id(document_id: str) -> str:
    return "".join(ch if ch.isalnum() or ch in {"-", "_"} else "_" for ch in document_id)


def strip_code_fences(text: str) -> str:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        lines = cleaned.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        cleaned = "\n".join(lines).strip()
    return cleaned


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def write_json(path: Path, payload: object) -> None:
    write_text(path, json.dumps(payload, indent=2))


def build_run_dir(document_id: str) -> Path:
    return OUTPUTS_DIR / f"{utc_stamp()}_{sanitize_document_id(document_id)}"


def prepare_run(document_id: str, source: str, text_file: Path, output_dir: Path | None) -> Path:
    document_text = read_text(text_file)
    prompt = render_prompt(document_id=document_id, source=source, text=document_text)
    run_dir = output_dir or build_run_dir(document_id)
    run_dir.mkdir(parents=True, exist_ok=True)

    manifest = {
        "document_id": document_id,
        "source": source,
        "text_file": str(text_file.resolve()),
        "prompt_file": str((run_dir / "prompt.txt").resolve()),
        "raw_response_file": str((run_dir / "response.raw.txt").resolve()),
        "validated_json_file": str((run_dir / "metadata.validated.json").resolve()),
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
    }

    write_text(run_dir / "prompt.txt", prompt)
    write_json(run_dir / "manifest.json", manifest)
    return run_dir


def latest_run_dir() -> Path:
    if not OUTPUTS_DIR.exists():
        raise FileNotFoundError(f"No outputs directory found: {OUTPUTS_DIR}")

    run_dirs = [path for path in OUTPUTS_DIR.iterdir() if path.is_dir()]
    if not run_dirs:
        raise FileNotFoundError(f"No run directories found in: {OUTPUTS_DIR}")

    return max(run_dirs, key=lambda path: path.stat().st_mtime)


def parse_model_output(raw_text: str) -> dict:
    cleaned = strip_code_fences(raw_text)
    payload = json.loads(cleaned)
    if not isinstance(payload, dict):
        raise ValidationError("model output root must be a JSON object")
    return payload


def validate_payload(payload: dict) -> None:
    schema = load_json(SCHEMA_PATH)
    vocab = load_json(VOCAB_PATH)
    validate_schema_shape(payload, schema)
    validate_document_metadata(payload, vocab)


def finalize_run(run_dir: Path, raw_text: str) -> Path:
    """Parse model output, validate against V2, write response + validated JSON."""
    payload = parse_model_output(raw_text)
    validate_payload(payload)
    write_text(run_dir / "response.raw.txt", raw_text)
    write_json(run_dir / "metadata.validated.json", payload)
    return run_dir / "metadata.validated.json"


def merge_manifest(run_dir: Path, extra: dict) -> None:
    manifest_path = run_dir / "manifest.json"
    base = load_json(manifest_path)
    if not isinstance(base, dict):
        raise ValidationError("manifest.json must be a JSON object")
    merged = {**base, **extra}
    write_json(manifest_path, merged)


def ingest_run(run_dir: Path, response_file: Path | None, from_stdin: bool) -> Path:
    manifest_path = run_dir / "manifest.json"
    if not manifest_path.exists():
        raise FileNotFoundError(f"Missing manifest: {manifest_path}")

    raw_text = sys.stdin.read() if from_stdin else read_text(response_file)
    validated = finalize_run(run_dir, raw_text)
    merge_manifest(
        run_dir,
        {
            "completed_at_utc": datetime.now(timezone.utc).isoformat(),
            "extraction_mode": "ingest",
        },
    )
    return validated


def collect_pasted_response() -> str:
    print("PASTE_MODEL_JSON:")
    print("Paste the model response below.")
    print("When finished, enter a line containing only END_JSON and press Enter.")

    lines: list[str] = []
    while True:
        try:
            line = input()
        except EOFError:
            break
        if line.strip() == "END_JSON":
            break
        lines.append(line)
    return "\n".join(lines).strip()


def interactive_run(document_id: str, source: str, text_file: Path, output_dir: Path | None) -> tuple[Path, Path]:
    run_dir = prepare_run(
        document_id=document_id,
        source=source,
        text_file=text_file,
        output_dir=output_dir,
    )
    prompt_path = run_dir / "prompt.txt"

    print(f"INTERACTIVE_RUN: {run_dir}")
    print(f"PROMPT_FILE: {prompt_path}")
    print()
    print("PROMPT_START")
    print(read_text(prompt_path))
    print("PROMPT_END")
    print()

    raw_text = collect_pasted_response()
    finalize_run(run_dir, raw_text)
    merge_manifest(
        run_dir,
        {
            "completed_at_utc": datetime.now(timezone.utc).isoformat(),
            "extraction_mode": "interactive",
        },
    )
    return run_dir, run_dir / "metadata.validated.json"


def extract_run(
    document_id: str,
    source: str,
    text_file: Path,
    output_dir: Path | None,
    client: ExtractionModelClient,
    adapter_label: str,
) -> tuple[Path, Path]:
    run_dir = prepare_run(
        document_id=document_id,
        source=source,
        text_file=text_file,
        output_dir=output_dir,
    )
    prompt = read_text(run_dir / "prompt.txt")
    raw_text = client.complete(prompt)
    validated = finalize_run(run_dir, raw_text)
    merge_manifest(
        run_dir,
        {
            "model_adapter": adapter_label,
            "completed_at_utc": datetime.now(timezone.utc).isoformat(),
            "extraction_mode": "model",
        },
    )
    return run_dir, validated


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Local extraction runner for RAG Template V2.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    prepare = subparsers.add_parser("prepare", help="Render a prompt and create a run directory.")
    prepare.add_argument("--document-id", required=True)
    prepare.add_argument("--source", required=True)
    prepare.add_argument("--text-file", required=True)
    prepare.add_argument("--output-dir")

    ingest = subparsers.add_parser("ingest", help="Validate a model response and save the validated JSON.")
    ingest.add_argument("--run-dir", required=True)
    ingest.add_argument("--response-file")
    ingest.add_argument("--stdin", action="store_true")

    interactive = subparsers.add_parser(
        "interactive",
        help="Prepare a run, print the prompt, accept pasted model JSON, and validate it in one step.",
    )
    interactive.add_argument("--document-id", required=True)
    interactive.add_argument("--source", required=True)
    interactive.add_argument("--text-file", required=True)
    interactive.add_argument("--output-dir")

    latest = subparsers.add_parser("latest", help="Show the most recent run directory.")
    latest.add_argument("--print-prompt", action="store_true")

    extract = subparsers.add_parser(
        "extract",
        help="Prepare a run, call a pluggable model adapter, validate, and save outputs.",
    )
    extract.add_argument("--document-id", required=True)
    extract.add_argument("--source", required=True)
    extract.add_argument("--text-file", required=True)
    extract.add_argument("--output-dir")
    extract.add_argument(
        "--adapter",
        required=True,
        help="Model adapter: file:<path>, ollama:<model_name>, or openai:<model_name>",
    )
    extract.add_argument(
        "--ollama-url",
        default="http://127.0.0.1:11434",
        help="Base URL for ollama: adapter (default: http://127.0.0.1:11434)",
    )

    retrieval = subparsers.add_parser(
        "retrieval",
        help="After validation, compute code-owned retrieval features (separate from extraction_confidence).",
    )
    retrieval.add_argument("--run-dir", required=True, help="Run folder containing metadata.validated.json")
    retrieval.add_argument("--query", required=True)
    retrieval.add_argument(
        "--embedding-ref",
        help="Optional path/URI to an embedding sidecar (recorded only; vectors stay out of metadata JSON).",
    )
    retrieval.add_argument(
        "--policy-json",
        help="Optional document policy JSON; when set, ACL is enforced before scoring.",
    )
    retrieval.add_argument(
        "--user-roles",
        help="Comma-separated roles for policy checks (used with --policy-json).",
    )

    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()

    try:
        if args.command == "prepare":
            output_dir = Path(args.output_dir) if args.output_dir else None
            run_dir = prepare_run(
                document_id=args.document_id,
                source=args.source,
                text_file=Path(args.text_file),
                output_dir=output_dir,
            )
            print(f"PREPARED_RUN: {run_dir}")
            print(f"PROMPT_FILE: {run_dir / 'prompt.txt'}")
            print(f"MANIFEST_FILE: {run_dir / 'manifest.json'}")
            return 0

        if args.command == "ingest":
            if bool(args.response_file) == bool(args.stdin):
                print("ERROR: provide exactly one of --response-file or --stdin")
                return 2
            validated_file = ingest_run(
                run_dir=Path(args.run_dir),
                response_file=Path(args.response_file) if args.response_file else None,
                from_stdin=args.stdin,
            )
            print(f"VALIDATED_METADATA: {validated_file}")
            return 0

        if args.command == "interactive":
            output_dir = Path(args.output_dir) if args.output_dir else None
            run_dir, validated_file = interactive_run(
                document_id=args.document_id,
                source=args.source,
                text_file=Path(args.text_file),
                output_dir=output_dir,
            )
            print()
            print(f"VALIDATED_METADATA: {validated_file}")
            print(f"RUN_DIR: {run_dir}")
            return 0

        if args.command == "latest":
            run_dir = latest_run_dir()
            print(f"LATEST_RUN: {run_dir}")
            print(f"PROMPT_FILE: {run_dir / 'prompt.txt'}")
            print(f"MANIFEST_FILE: {run_dir / 'manifest.json'}")
            if args.print_prompt:
                print()
                print("PROMPT_START")
                print(read_text(run_dir / "prompt.txt"))
                print("PROMPT_END")
            return 0

        if args.command == "extract":
            client, adapter_label = build_client(
                args.adapter,
                ollama_url=args.ollama_url,
            )
            output_dir = Path(args.output_dir) if args.output_dir else None
            run_dir, validated_file = extract_run(
                document_id=args.document_id,
                source=args.source,
                text_file=Path(args.text_file),
                output_dir=output_dir,
                client=client,
                adapter_label=adapter_label,
            )
            print(f"EXTRACT_RUN: {run_dir}")
            print(f"VALIDATED_METADATA: {validated_file}")
            return 0

        if args.command == "retrieval":
            run_dir = Path(args.run_dir)
            meta_path = run_dir / "metadata.validated.json"
            if not meta_path.exists():
                raise FileNotFoundError(f"Missing validated metadata: {meta_path}")
            doc = load_json(meta_path)
            if not isinstance(doc, dict):
                raise ValidationError("metadata.validated.json must be a JSON object")
            if getattr(args, "policy_json", None):
                roles_raw = args.user_roles or ""
                roles = [r.strip() for r in roles_raw.split(",") if r.strip()]
                pol_path = Path(args.policy_json)
                policy = load_policy(pol_path)
                validate_policy_shape(policy)
                if policy.get("document_id") != doc.get("document_id"):
                    raise PolicyError("policy document_id does not match metadata document_id")
                assert_retrieval_allowed(policy, roles)
            feats = build_retrieval_features(
                doc,
                args.query,
                embedding_ref=args.embedding_ref,
            )
            validate_retrieval_features(feats)
            out_path = run_dir / "retrieval_features.json"
            write_json(out_path, feats)
            print(f"RETRIEVAL_FEATURES: {out_path}")
            return 0

        print(f"ERROR: unsupported command {args.command}")
        return 2
    except FileNotFoundError as exc:
        print(f"RUNNER_ERROR: file not found: {exc}")
        return 1
    except json.JSONDecodeError as exc:
        print(f"RUNNER_ERROR: invalid JSON: {exc}")
        return 1
    except ValidationError as exc:
        print(f"RUNNER_ERROR: validation failed: {exc}")
        return 1
    except (ValueError, RuntimeError, PolicyError) as exc:
        print(f"RUNNER_ERROR: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
