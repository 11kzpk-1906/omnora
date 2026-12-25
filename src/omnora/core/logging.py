"""Logging setup with predictable output and no implicit file collection."""

from __future__ import annotations

import logging

_VALID_LEVELS = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}


def configure_logging(level: str = "INFO") -> logging.Logger:
    """Configure the OMNORA logger once and return it."""
    normalized = level.upper()
    if normalized not in _VALID_LEVELS:
        raise ValueError(f"Unsupported log level: {level}")

    logger = logging.getLogger("omnora")
    logger.setLevel(getattr(logging, normalized))
    logger.propagate = False

    if not logger.handlers:
        stream_handler = logging.StreamHandler()
        stream_handler.setFormatter(
            logging.Formatter("%(asctime)s | %(levelname)s | %(name)s | %(message)s")
        )
        logger.addHandler(stream_handler)

    for configured_handler in logger.handlers:
        configured_handler.setLevel(getattr(logging, normalized))
    return logger
