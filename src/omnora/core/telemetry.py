"""Opt-in Sentry error, performance, and AI-call monitoring."""

from __future__ import annotations

import os
from collections.abc import Callable
from importlib import import_module
from typing import cast

from omnora import __version__


def _sample_rate(name: str, default: float = 0.0) -> float:
    """Read a Sentry sampling rate, constrained to the inclusive 0–1 range."""
    raw_value = os.environ.get(name)
    if raw_value is None:
        return default

    try:
        value = float(raw_value)
    except ValueError as exc:
        raise ValueError(f"{name} must be a number between 0.0 and 1.0.") from exc

    if not 0.0 <= value <= 1.0:
        raise ValueError(f"{name} must be a number between 0.0 and 1.0.")

    return value


def init_sentry() -> bool:
    """Initialize Sentry only when the user explicitly supplies a DSN.

    AI prompt and response content remain excluded from telemetry. AI span
    metadata is available when tracing is explicitly enabled.

    Returns True when monitoring is initialized and False when it is disabled.
    """
    dsn = os.environ.get("SENTRY_DSN", "").strip()

    if not dsn:
        return False

    try:
        sdk = import_module("sentry_sdk")
    except ImportError as exc:
        raise RuntimeError(
            "Sentry is configured but the SDK is missing. "
            'Install it with: python -m pip install -e ".[monitoring]"'
        ) from exc

    sentry_init = cast(Callable[..., None], sdk.init)

    sentry_init(
        dsn=dsn,
        release=f"omnora@{__version__}",
        environment=os.environ.get("OMNORA_ENVIRONMENT", "development"),
        send_default_pii=False,
        data_collection={"gen_ai": {"inputs": False, "outputs": False}},
        traces_sample_rate=_sample_rate("OMNORA_SENTRY_TRACES_SAMPLE_RATE"),
        profile_session_sample_rate=_sample_rate(
            "OMNORA_SENTRY_PROFILE_SESSION_SAMPLE_RATE"
        ),
    )

    return True
