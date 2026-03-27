import argparse
from pathlib import Path


ROOT = Path(__file__).resolve().parent
PROMPT_TEMPLATE_PATH = ROOT / "document_metadata_prompt.txt"
VOCAB_PATH = ROOT / "controlled_vocabularies.json"


def load_text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def render_prompt(document_id: str, source: str, text: str) -> str:
    template = load_text(PROMPT_TEMPLATE_PATH)
    vocab = load_text(VOCAB_PATH)
    return (
        template.replace("{{DOCUMENT_ID}}", document_id)
        .replace("{{SOURCE}}", source)
        .replace("{{CONTROLLED_VOCABULARIES_JSON}}", vocab)
        .replace("{{DOCUMENT_TEXT}}", text)
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Render the V2 document metadata prompt.")
    parser.add_argument("--document-id", required=True)
    parser.add_argument("--source", required=True)
    parser.add_argument("--text-file", required=True)
    args = parser.parse_args()

    text = load_text(Path(args.text_file))
    prompt = render_prompt(args.document_id, args.source, text)

    print(prompt)


if __name__ == "__main__":
    main()
