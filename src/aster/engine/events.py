"""In-process event bus. Typed events, per-session sequence numbers (D-019)."""

from __future__ import annotations

import itertools
import threading
import time
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class Event:
    type: str
    session_id: str
    seq: int
    ts: float
    data: dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return {
            "type": self.type,
            "session_id": self.session_id,
            "seq": self.seq,
            "ts": self.ts,
            **self.data,
        }


class EventBus:
    """Synchronous fan-out. Handlers must not block; heavy work goes to a worker."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._seq: dict[str, itertools.count] = defaultdict(itertools.count)
        self._handlers: dict[str, list[Callable[[Event], None]]] = defaultdict(list)
        self._history: list[Event] = []
        self._history_limit = 500

    def subscribe(self, event_type: str, handler: Callable[[Event], None]) -> None:
        with self._lock:
            self._handlers[event_type].append(handler)

    def emit(self, event_type: str, session_id: str, **data: Any) -> Event:
        with self._lock:
            seq = next(self._seq[session_id])
            handlers = list(self._handlers.get(event_type, ())) + list(
                self._handlers.get("*", ())
            )
        event = Event(event_type, session_id, seq, time.time(), data)
        with self._lock:
            self._history.append(event)
            if len(self._history) > self._history_limit:
                del self._history[: len(self._history) - self._history_limit]
        for handler in handlers:
            handler(event)
        return event

    def replay(self, session_id: str, after_seq: int = -1) -> list[Event]:
        with self._lock:
            return [e for e in self._history if e.session_id == session_id and e.seq > after_seq]
