"""Pluggable model transport for metadata extraction. Adapters are swappable; prompts stay deterministic."""

from __future__ import annotations

import importlib
import json
import os
import urllib.error
import urllib.request
from pathlib import Path
from typing import Protocol, runtime_checkable

ROOT = Path(__file__).resolve().parent
ENV_SEARCH_PATHS = (
    ROOT / ".env",
    ROOT.parent / ".env",
)


@runtime_checkable
class ExtractionModelClient(Protocol):
    """Local adapter: given the full rendered prompt, return the model's raw text (JSON or fenced JSON)."""

    def complete(self, prompt: str) -> str: ...


class FileResponseClient:
    """Returns a fixed file as the model response (tests, golden replay, scripted runs)."""

    def __init__(self, path: Path) -> None:
        self._path = path

    def complete(self, prompt: str) -> str:
        del prompt
        return self._path.read_text(encoding="utf-8")


def _strip_wrapping_quotes(value: str) -> str:
    if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
        return value[1:-1]
    return value


def load_local_env(
    *,
    env: dict[str, str] | os._Environ[str] | None = None,
    env_files: tuple[Path, ...] | None = None,
) -> dict[str, str]:
    """
    Load missing environment variables from local .env files without overriding exported vars.
    Search order prefers rag_template_v2/.env, then repo-root .env.
    """
    target_env = env if env is not None else os.environ
    files = env_files if env_files is not None else ENV_SEARCH_PATHS
    loaded: dict[str, str] = {}

    for env_file in files:
        if not env_file.is_file():
            continue
        for raw_line in env_file.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#"):
                continue
            if line.startswith("export "):
                line = line[7:].strip()
            if "=" not in line:
                continue
            key, value = line.split("=", 1)
            key = key.strip()
            value = _strip_wrapping_quotes(value.strip())
            if key and key not in target_env:
                target_env[key] = value
                loaded[key] = value

    return loaded


class OllamaClient:
    """Calls a local Ollama HTTP API (/api/generate, non-streaming)."""

    def __init__(self, model: str, base_url: str = "http://127.0.0.1:11434") -> None:
        self._model = model
        self._base_url = base_url.rstrip("/")

    def complete(self, prompt: str) -> str:
        body = json.dumps(
            {"model": self._model, "prompt": prompt, "stream": False},
            ensure_ascii=False,
        ).encode("utf-8")
        req = urllib.request.Request(
            f"{self._base_url}/api/generate",
            data=body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=600) as resp:
                payload = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            raise RuntimeError(f"Ollama HTTP {exc.code}: {detail}") from exc
        except urllib.error.URLError as exc:
            raise RuntimeError(f"Ollama connection failed: {exc}") from exc

        text = payload.get("response")
        if not isinstance(text, str) or not text.strip():
            raise RuntimeError("Ollama returned empty or non-string response")
        return text


class OpenAIClient:
    """Calls the OpenAI Responses API using the official Python SDK."""

    def __init__(self, model: str, api_key: str, base_url: str | None = None) -> None:
        self._model = model
        self._api_key = api_key
        self._base_url = base_url
        self._client = self._build_sdk_client()

    def _build_sdk_client(self):
        try:
            module = importlib.import_module("openai")
        except ImportError as exc:
            raise RuntimeError(
                "OpenAI package not installed. Install requirements.txt to use openai: adapters."
            ) from exc

        client_cls = getattr(module, "OpenAI", None)
        if client_cls is None:
            raise RuntimeError("Installed openai package does not expose OpenAI client")

        kwargs = {"api_key": self._api_key}
        if self._base_url:
            kwargs["base_url"] = self._base_url
        return client_cls(**kwargs)

    def complete(self, prompt: str) -> str:
        response = self._client.responses.create(
            model=self._model,
            input=prompt,
        )
        text = getattr(response, "output_text", None)
        if not isinstance(text, str) or not text.strip():
            raise RuntimeError("OpenAI returned empty or non-string response")
        return text


def build_client(adapter_spec: str, *, ollama_url: str | None = None) -> tuple[ExtractionModelClient, str]:
    """
    Build a client from a compact spec:
    - file:<path> — read response text from path (absolute or relative to CWD)
    - ollama:<model> — POST to Ollama /api/generate (use --ollama-url to override base)
    - openai:<model> — call OpenAI Responses API using OPENAI_API_KEY from env or .env
    """
    spec = adapter_spec.strip()
    if spec.startswith("file:"):
        path = Path(spec[5:].strip()).expanduser().resolve()
        if not path.is_file():
            raise FileNotFoundError(f"adapter file not found: {path}")
        return FileResponseClient(path), f"file:{path}"

    if spec.startswith("ollama:"):
        model = spec[7:].strip()
        if not model:
            raise ValueError("ollama adapter requires a model name, e.g. ollama:llama3.2")
        base = (ollama_url or "http://127.0.0.1:11434").rstrip("/")
        return OllamaClient(model, base), f"ollama:{model}@{base}"

    if spec.startswith("openai:"):
        load_local_env()
        model = spec[7:].strip()
        if not model:
            raise ValueError("openai adapter requires a model name, e.g. openai:gpt-5")
        api_key = os.environ.get("OPENAI_API_KEY", "").strip()
        if not api_key:
            raise RuntimeError(
                "OPENAI_API_KEY is required for openai: adapters. Set it in your shell or in a local .env file."
            )
        base_url = os.environ.get("OPENAI_BASE_URL", "").strip() or None
        return OpenAIClient(model, api_key=api_key, base_url=base_url), f"openai:{model}"

    raise ValueError(f"unsupported adapter spec: {adapter_spec!r} (use file:..., ollama:..., or openai:...)")
