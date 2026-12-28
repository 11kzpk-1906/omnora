"""Tests for opt-in Sentry monitoring."""

import sys
from types import SimpleNamespace

import pytest

from omnora.core.telemetry import init_sentry


def test_sentry_is_disabled_without_dsn(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("SENTRY_DSN", raising=False)
    assert init_sentry() is False


def test_sentry_initializes_with_explicit_dsn(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: dict[str, object] = {}

    def fake_init(**kwargs: object) -> None:
        captured.update(kwargs)

    monkeypatch.setenv("SENTRY_DSN", "https://public@example.ingest.sentry.io/1")
    monkeypatch.setenv("OMNORA_ENVIRONMENT", "test")
    monkeypatch.setenv("OMNORA_SENTRY_TRACES_SAMPLE_RATE", "0.25")
    monkeypatch.setenv("OMNORA_SENTRY_PROFILE_SESSION_SAMPLE_RATE", "0.1")
    monkeypatch.setitem(sys.modules, "sentry_sdk", SimpleNamespace(init=fake_init))

    assert init_sentry() is True
    assert captured["dsn"] == "https://public@example.ingest.sentry.io/1"
    assert captured["environment"] == "test"
    assert captured["send_default_pii"] is False
    assert captured["traces_sample_rate"] == 0.25
    assert captured["profile_session_sample_rate"] == 0.1


@pytest.mark.parametrize(
    "value",
    ["not-a-number", "-0.1", "1.1"],
)
def test_sentry_rejects_invalid_sampling_rates(
    monkeypatch: pytest.MonkeyPatch,
    value: str,
) -> None:
    monkeypatch.setenv("SENTRY_DSN", "https://public@example.ingest.sentry.io/1")
    monkeypatch.setenv("OMNORA_SENTRY_TRACES_SAMPLE_RATE", value)
    monkeypatch.setitem(sys.modules, "sentry_sdk", SimpleNamespace(init=lambda **kwargs: None))

    with pytest.raises(ValueError, match="OMNORA_SENTRY_TRACES_SAMPLE_RATE"):
        init_sentry()
