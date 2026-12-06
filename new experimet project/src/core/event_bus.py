"""A tiny synchronous publish/subscribe event bus.

The backtester and live loop share this interface so strategies do not need to
know whether they are running against history or a live feed.
"""

from __future__ import annotations

from collections import defaultdict
from typing import Any, Callable, DefaultDict

Handler = Callable[[Any], None]


class EventBus:
    def __init__(self) -> None:
        self._handlers: DefaultDict[str, list[Handler]] = defaultdict(list)

    def subscribe(self, event_type: str, handler: Handler) -> None:
        self._handlers[event_type].append(handler)

    def unsubscribe(self, event_type: str, handler: Handler) -> None:
        if handler in self._handlers.get(event_type, []):
            self._handlers[event_type].remove(handler)

    def publish(self, event_type: str, payload: Any = None) -> None:
        for handler in list(self._handlers.get(event_type, [])):
            handler(payload)
