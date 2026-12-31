"""Tests for the optional loopback-only local explanation provider."""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from omnora.intelligence.explain import MAX_RESPONSE_BYTES, OllamaExplainer
from omnora.intelligence.health import build_project_health_report


class FakeResponse:
    def __init__(self, payload: bytes) -> None:
        self.payload = payload

    def __enter__(self) -> FakeResponse:
        return self

    def __exit__(self, *args: object) -> None:
        return None

    def read(self, size: int = -1) -> bytes:
        return self.payload[:size]


class FakeOpener:
    def __init__(self, response: FakeResponse) -> None:
        self.response = response
        self.request: urllib.request.Request | None = None
        self.timeout: float | None = None

    def open(self, request: urllib.request.Request, timeout: float) -> FakeResponse:
        self.request = request
        self.timeout = timeout
        return self.response


def test_local_explainer_sends_only_aggregate_metrics(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    source = tmp_path / "service.py"
    source.write_text(
        "def collect(items=[]):\n    return items\n", encoding="utf-8"
    )
    report = build_project_health_report(tmp_path)
    opener = FakeOpener(FakeResponse(b'{"response":"Review the mutable default first."}'))
    monkeypatch.setattr(urllib.request, "build_opener", lambda *args: opener)

    result = OllamaExplainer("local-model").explain(report)

    assert result.provider == "ollama-local"
    assert result.model == "local-model"
    assert "mutable default" in result.explanation
    assert opener.request is not None
    request_payload: dict[str, Any] = json.loads(opener.request.data or b"{}")
    prompt = request_payload["prompt"]
    assert "source_files" in prompt
    assert "service.py" not in prompt
    assert "def collect" not in prompt
    assert opener.timeout == 30


def test_local_explainer_records_metadata_only_sentry_span(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    report = build_project_health_report(tmp_path)
    opener = FakeOpener(
        FakeResponse(
            b'{"model":"local-model","response":"Done.","prompt_eval_count":12,'
            b'"eval_count":7}'
        )
    )
    monkeypatch.setattr(urllib.request, "build_opener", lambda *args: opener)
    captured: dict[str, Any] = {}

    class FakeSpan:
        def set_data(self, key: str, value: Any) -> None:
            captured[key] = value

    @contextmanager
    def fake_start_span(*, op: str, description: str) -> Iterator[FakeSpan]:
        captured["op"] = op
        captured["description"] = description
        yield FakeSpan()

    monkeypatch.setattr(
        "omnora.intelligence.explain.import_module",
        lambda name: SimpleNamespace(start_span=fake_start_span),
    )

    OllamaExplainer("local-model").explain(report)

    assert captured == {
        "op": "gen_ai.chat",
        "description": "chat local-model",
        "gen_ai.operation.name": "chat",
        "gen_ai.provider.name": "ollama",
        "gen_ai.request.model": "local-model",
        "gen_ai.response.model": "local-model",
        "gen_ai.usage.input_tokens": 12,
        "gen_ai.usage.output_tokens": 7,
    }
    assert "gen_ai.input.messages" not in captured
    assert "gen_ai.output.messages" not in captured


def test_rejects_non_loopback_and_invalid_urls() -> None:
    with pytest.raises(ValueError, match="loopback"):
        OllamaExplainer("model", base_url="http://example.com:11434")
    with pytest.raises(ValueError, match="plain HTTP"):
        OllamaExplainer("model", base_url="https://127.0.0.1:11434")
    with pytest.raises(ValueError, match="literal loopback"):
        OllamaExplainer("model", base_url="http://localhost:11434")
    with pytest.raises(ValueError, match="port"):
        OllamaExplainer("model", base_url="http://127.0.0.1:0")
    assert OllamaExplainer("model", base_url="http://[::1]:11434").base_url == (
        "http://[::1]:11434"
    )


def test_rejects_invalid_model_and_timeout() -> None:
    with pytest.raises(ValueError, match="model name"):
        OllamaExplainer(" ")
    with pytest.raises(ValueError, match="Timeout"):
        OllamaExplainer("model", timeout_seconds=0)


def test_rejects_oversized_and_invalid_responses(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    report = build_project_health_report(tmp_path)
    large = FakeOpener(FakeResponse(b"x" * (MAX_RESPONSE_BYTES + 1)))
    monkeypatch.setattr(urllib.request, "build_opener", lambda *args: large)
    with pytest.raises(RuntimeError, match="size limit"):
        OllamaExplainer("model").explain(report)

    malformed = FakeOpener(FakeResponse(b"not-json"))
    monkeypatch.setattr(urllib.request, "build_opener", lambda *args: malformed)
    with pytest.raises(RuntimeError, match="invalid JSON"):
        OllamaExplainer("model").explain(report)


def test_rejects_redirects(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    report = build_project_health_report(tmp_path)

    class RedirectingOpener:
        def open(self, request: urllib.request.Request, timeout: float) -> FakeResponse:
            raise urllib.error.HTTPError(
                request.full_url, 302, "redirect", {}, None
            )

    monkeypatch.setattr(urllib.request, "build_opener", lambda *args: RedirectingOpener())
    with pytest.raises(RuntimeError, match="Could not reach the local Ollama"):
        OllamaExplainer("model").explain(report)


def test_rejects_non_loopback_ip_and_invalid_ports() -> None:
    with pytest.raises(ValueError, match="Only loopback"):
        OllamaExplainer("model", base_url="http://8.8.8.8:11434")
    with pytest.raises(ValueError, match="invalid port"):
        OllamaExplainer("model", base_url="http://127.0.0.1:99999")
    with pytest.raises(ValueError, match="between 1 and 65535"):
        OllamaExplainer("model", base_url="http://127.0.0.1:0")


def test_redirect_handler_never_redirects() -> None:
    from omnora.intelligence.explain import _NoRedirect

    handler = _NoRedirect()
    assert (
        handler.redirect_request(None, None, 302, "Found", None, "http://127.0.0.1/")
        is None
    )


def test_rejects_empty_explanation_text(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    (tmp_path / "service.py").write_text("x = 1\n", encoding="utf-8")
    report = build_project_health_report(tmp_path)
    opener = FakeOpener(FakeResponse(b'{"response":"   "}'))
    monkeypatch.setattr(urllib.request, "build_opener", lambda *args: opener)

    with pytest.raises(RuntimeError, match="did not contain explanation text"):
        OllamaExplainer("local-model").explain(report)
