"""Optional, loopback-only explanations for aggregate project-health metrics."""

from __future__ import annotations

import ipaddress
import json
import urllib.error
import urllib.request
from collections import Counter
from contextlib import nullcontext
from dataclasses import dataclass
from datetime import UTC, datetime
from email.message import Message
from importlib import import_module
from typing import Any, IO
from urllib.parse import urlsplit

from omnora.intelligence.health import ProjectHealthReport

MAX_RESPONSE_BYTES = 256_000


@dataclass(frozen=True, slots=True)
class LocalExplanation:
    """A generated explanation from an explicitly selected local model."""

    provider: str
    model: str
    explanation: str
    generated_at: str


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(
        self,
        request: urllib.request.Request,
        file_pointer: IO[bytes],
        code: int,
        message: str,
        headers: Message,
        new_url: str,
    ) -> None:
        return None


class OllamaExplainer:
    """Call an Ollama API bound to a literal loopback IP address only."""

    def __init__(
        self,
        model: str,
        *,
        base_url: str = "http://127.0.0.1:11434",
        timeout_seconds: int = 30,
    ) -> None:
        if not model.strip():
            raise ValueError("A local model name is required.")
        if isinstance(timeout_seconds, bool) or not 1 <= timeout_seconds <= 120:
            raise ValueError("Timeout must be between 1 and 120 seconds.")

        parsed = urlsplit(base_url)
        if (
            parsed.scheme != "http"
            or not parsed.hostname
            or parsed.username is not None
            or parsed.password is not None
            or parsed.path not in {"", "/"}
            or parsed.query
            or parsed.fragment
        ):
            raise ValueError("Ollama URL must be a plain HTTP loopback address.")
        try:
            address = ipaddress.ip_address(parsed.hostname)
        except ValueError as exc:
            raise ValueError(
                "Use a literal loopback IP such as 127.0.0.1 or ::1."
            ) from exc
        if not address.is_loopback:
            raise ValueError("Only loopback Ollama endpoints are allowed.")
        try:
            port = parsed.port if parsed.port is not None else 11434
        except ValueError as exc:
            raise ValueError("Ollama URL contains an invalid port.") from exc
        if not 1 <= port <= 65535:
            raise ValueError("Ollama port must be between 1 and 65535.")

        host = f"[{parsed.hostname}]" if address.version == 6 else parsed.hostname
        self.base_url = f"http://{host}:{port}"
        self.model = model.strip()
        self.timeout_seconds = timeout_seconds

    def explain(self, report: ProjectHealthReport) -> LocalExplanation:
        """Ask the local model to explain aggregate metrics, never source contents."""
        category_counts = Counter(item.category for item in report.findings)
        severity_counts = Counter(item.severity for item in report.findings)
        summary = {
            "metrics": {
                "source_files": report.source_files,
                "python_files": report.python_files,
                "classes": report.classes,
                "functions": report.functions,
                "todo_markers": report.todo_markers,
                "duplicate_groups": report.duplicate_groups,
                "pattern_findings": report.pattern_findings,
                "total_findings": len(report.findings),
                "files_skipped": report.files_skipped,
                "syntax_errors": report.syntax_errors,
            },
            "findings_by_category": dict(sorted(category_counts.items())),
            "findings_by_severity": dict(sorted(severity_counts.items())),
        }
        prompt = (
            "Explain these aggregate software-project health metrics to a developer. "
            "Identify reasonable priorities, state uncertainty, and do not claim that "
            "a metric proves a defect. No source code or file paths are included.\n\n"
            f"Metrics JSON:\n{json.dumps(summary, sort_keys=True)}"
        )
        request_body = json.dumps(
            {
                "model": self.model,
                "prompt": prompt,
                "stream": False,
                "options": {"temperature": 0.2, "num_ctx": 2048},
            }
        ).encode("utf-8")
        request = urllib.request.Request(
            f"{self.base_url}/api/generate",
            data=request_body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        opener = urllib.request.build_opener(_NoRedirect())

        try:
            sdk = import_module("sentry_sdk")
            span_context = sdk.start_span(
                op="gen_ai.chat",
                description=f"chat {self.model}",
            )
        except ImportError:
            span_context = nullcontext()

        with span_context as span:
            try:
                with opener.open(request, timeout=self.timeout_seconds) as response:
                    raw = response.read(MAX_RESPONSE_BYTES + 1)
            except (OSError, urllib.error.URLError, urllib.error.HTTPError) as exc:
                raise RuntimeError(
                    "Could not reach the local Ollama service. Check that it is running "
                    "on the configured loopback address."
                ) from exc
            if len(raw) > MAX_RESPONSE_BYTES:
                raise RuntimeError("Local model response exceeded the response size limit.")
            try:
                payload = json.loads(raw)
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise RuntimeError("Local model returned an invalid JSON response.") from exc
            explanation = payload.get("response") if isinstance(payload, dict) else None
            if not isinstance(explanation, str) or not explanation.strip():
                raise RuntimeError("Local model response did not contain explanation text.")

            if span is not None:
                span.set_data("gen_ai.operation.name", "chat")
                span.set_data("gen_ai.provider.name", "ollama")
                span.set_data("gen_ai.request.model", self.model)
                if isinstance(payload, dict):
                    response_model = payload.get("model")
                    if isinstance(response_model, str):
                        span.set_data("gen_ai.response.model", response_model)
                    prompt_tokens = payload.get("prompt_eval_count")
                    if isinstance(prompt_tokens, int):
                        span.set_data("gen_ai.usage.input_tokens", prompt_tokens)
                    completion_tokens = payload.get("eval_count")
                    if isinstance(completion_tokens, int):
                        span.set_data("gen_ai.usage.output_tokens", completion_tokens)

        return LocalExplanation(
            provider="ollama-local",
            model=self.model,
            explanation=explanation.strip(),
            generated_at=datetime.now(UTC).isoformat(),
        )
