"""Turn loop. One paid model call per turn lives here eventually (D-019).

For now the pipeline is real except the lane: reflex -> state -> lane -> editor
-> store -> events. The FakeLane keeps the whole path testable offline.
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass
from typing import Protocol

from .editor import edit
from .events import EventBus
from .state import Mood, StateEngine
from .store import Store


class Lane(Protocol):
    def reply(self, *, system: str, messages: list[dict[str, str]], max_words: int) -> str: ...


class FakeLane:
    """Deterministic stand-in used by tests and the offline shell."""

    def __init__(self, canned: str = "Fair enough.") -> None:
        self.canned = canned

    def reply(self, *, system: str, messages: list[dict[str, str]], max_words: int) -> str:
        return self.canned


@dataclass
class TurnResult:
    text: str
    reasons: list[str]
    mood: dict[str, float]
    latency_ms: int


DOWN_WORDS = ("exhausted", "drained", "rough day", "tired", "fed up", "burnt out")
STALL_WORDS = ("should i", "maybe i", "not sure", "keep going back", "thinking about")


def _looks_down(text: str) -> bool:
    low = text.lower()
    return any(word in low for word in DOWN_WORDS)


def _looks_stalled(text: str) -> bool:
    low = text.lower()
    return any(word in low for word in STALL_WORDS)


class Engine:
    def __init__(
        self,
        store: Store,
        bus: EventBus | None = None,
        lane: Lane | None = None,
        state: StateEngine | None = None,
        persona_block: str = "",
    ) -> None:
        self.store = store
        self.bus = bus or EventBus()
        self.lane = lane or FakeLane()
        self.state = state or self._load_state()
        self.persona_block = persona_block

    # state persistence -----------------------------------------------------
    def _load_state(self) -> StateEngine:
        raw = self.store.get_meta("mood")
        if not raw:
            return StateEngine()
        try:
            data = json.loads(raw)
            return StateEngine(Mood(**{k: float(v) for k, v in data.items()}))
        except (ValueError, TypeError):
            return StateEngine()

    def save_state(self) -> None:
        self.store.set_meta("mood", json.dumps(self.state.mood.as_dict()))

    # turn ------------------------------------------------------------------
    def respond(self, text: str, session_id: str = "main") -> str:
        started = time.perf_counter()
        self.bus.emit("turn.started", session_id, text=text)

        down = _looks_down(text)
        stalled = _looks_stalled(text)
        self.state.appraise(down=down, stalled=stalled)
        self.store.add_message(session_id, "user", text)

        max_words = self.state.length_budget()
        system = "\n".join(
            part for part in (self.persona_block, f"[state] {self.state.mood.describe()}") if part
        )
        history = [
            {"role": m["role"], "content": m["text"]}
            for m in self.store.recent_messages(session_id, limit=8)
        ]

        self.bus.emit("turn.status", session_id, stage="thinking")
        raw = self.lane.reply(system=system, messages=history, max_words=max_words)

        result = edit(raw, max_words=max_words)
        if result.reasons:
            self.store.log("edit", ",".join(result.reasons))
        if not result.text:
            self.store.log("miss", "empty reply after editing")
            result.text = "…hm."

        self.store.add_message(session_id, "assistant", result.text)
        self.save_state()

        latency_ms = int((time.perf_counter() - started) * 1000)
        self.bus.emit("turn.ended", session_id, text=result.text, latency_ms=latency_ms)
        return result.text
