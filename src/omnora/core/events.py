"""Typed in-process events for decoupled OMNORA components."""

from __future__ import annotations

from collections.abc import Callable
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import UTC, datetime


@dataclass(frozen=True, slots=True)
class Event:
    """An immutable event; payloads should contain non-sensitive metadata."""

    name: str
    payload: dict[str, object] = field(default_factory=dict)
    occurred_at: datetime = field(default_factory=lambda: datetime.now(UTC))


EventHandler = Callable[[Event], None]


class EventBus:
    """Synchronous event dispatcher with explicit subscription lifecycle."""

    def __init__(self) -> None:
        self._handlers: dict[str, list[EventHandler]] = defaultdict(list)

    def subscribe(self, event_name: str, handler: EventHandler) -> Callable[[], None]:
        if not event_name.strip():
            raise ValueError("event_name cannot be empty")
        self._handlers[event_name].append(handler)

        def unsubscribe() -> None:
            handlers = self._handlers.get(event_name, [])
            if handler in handlers:
                handlers.remove(handler)
            if not handlers:
                self._handlers.pop(event_name, None)

        return unsubscribe

    def publish(self, event: Event) -> int:
        """Dispatch to a snapshot of subscribers and return handler count."""
        handlers = tuple(self._handlers.get(event.name, ()))
        for handler in handlers:
            handler(event)
        return len(handlers)
