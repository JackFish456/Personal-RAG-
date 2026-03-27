import os
import sys
import types
import unittest
from pathlib import Path
from unittest import mock

import model_client
from model_client import build_client, load_local_env
from _helpers import workspace_tempdir


class _FakeResponse:
    def __init__(self, text: str) -> None:
        self.output_text = text


class _FakeResponsesAPI:
    def __init__(self, response_text: str) -> None:
        self._response_text = response_text
        self.calls: list[dict] = []

    def create(self, *, model: str, input: str):
        self.calls.append({"model": model, "input": input})
        return _FakeResponse(self._response_text)


class _FakeOpenAIClient:
    instances: list["_FakeOpenAIClient"] = []

    def __init__(self, *, api_key: str, base_url: str | None = None) -> None:
        self.api_key = api_key
        self.base_url = base_url
        self.responses = _FakeResponsesAPI('{"ok": true}')
        self.__class__.instances.append(self)


class TestModelClient(unittest.TestCase):
    def setUp(self) -> None:
        _FakeOpenAIClient.instances.clear()

    def test_load_local_env_populates_missing_key(self) -> None:
        with workspace_tempdir() as tmp:
            env_path = tmp / ".env"
            env_path.write_text("OPENAI_API_KEY=from-dotenv\n", encoding="utf-8")
            env: dict[str, str] = {}
            loaded = load_local_env(env=env, env_files=(env_path,))
            self.assertEqual(env["OPENAI_API_KEY"], "from-dotenv")
            self.assertEqual(loaded["OPENAI_API_KEY"], "from-dotenv")

    def test_load_local_env_does_not_override_exported_env(self) -> None:
        with workspace_tempdir() as tmp:
            env_path = tmp / ".env"
            env_path.write_text("OPENAI_API_KEY=from-dotenv\n", encoding="utf-8")
            env = {"OPENAI_API_KEY": "from-shell"}
            loaded = load_local_env(env=env, env_files=(env_path,))
            self.assertEqual(env["OPENAI_API_KEY"], "from-shell")
            self.assertEqual(loaded, {})

    def test_build_client_openai_uses_env_and_calls_sdk(self) -> None:
        fake_module = types.SimpleNamespace(OpenAI=_FakeOpenAIClient)
        with mock.patch.dict(sys.modules, {"openai": fake_module}, clear=False):
            with mock.patch.dict(os.environ, {"OPENAI_API_KEY": "test-key"}, clear=True):
                client, label = build_client("openai:gpt-5")
                self.assertEqual(label, "openai:gpt-5")
                raw = client.complete("return json")
        self.assertEqual(raw, '{"ok": true}')
        self.assertEqual(_FakeOpenAIClient.instances[0].api_key, "test-key")
        self.assertEqual(_FakeOpenAIClient.instances[0].responses.calls[0]["model"], "gpt-5")

    def test_build_client_openai_requires_key(self) -> None:
        with workspace_tempdir() as tmp:
            missing_env = tmp / ".env"
            missing_env.write_text("", encoding="utf-8")
            with mock.patch.dict(os.environ, {}, clear=True):
                with mock.patch.object(model_client, "ENV_SEARCH_PATHS", (missing_env,)):
                    with self.assertRaisesRegex(RuntimeError, "OPENAI_API_KEY"):
                        build_client("openai:gpt-5")

    def test_build_client_rejects_unknown_adapter(self) -> None:
        with self.assertRaisesRegex(ValueError, "unsupported adapter spec"):
            build_client("mystery:thing")


if __name__ == "__main__":
    unittest.main()
