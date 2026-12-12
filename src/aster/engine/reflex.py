"""Reflex layer: cheap, local, no quota (D-011).

Decides whether a turn needs the reasoning lane, and reads the user's state from
the text. Needle 3 will plug in here later behind a confidence gate; the
deterministic rules are the floor that must work without it.
"""

from __future__ import annotations

from dataclasses import dataclass

DOWN_WORDS = (
    "exhausted", "drained", "rough day", "tired", "fed up", "burnt out",
    "overwhelmed", "hate this", "giving up",
)
STALL_WORDS = (
    "should i", "maybe i", "not sure", "keep going back", "thinking about",
    "don't know whether", "do not know whether",
)
WORK_WORDS = (
    "fix", "refactor", "implement", "debug", "deploy", "build fails", "write a",
    "add a", "change the", "optimi", "migrate", "test fails", "traceback",
)
CONFLICT_WORDS = ("stupid", "useless", "shut up", "annoying", "wrong again")
LONG_INTENT = (
    "ideas", "explain", "how do", "how does", "why ", "compare", "plan", "step by step",
    "options", "design", "architecture", "debug", "review", "summarise", "summarize",
    "write a", "break down", "trade-off", "tradeoff", "teach me", "walk me through",
)


@dataclass
class Reflex:
    down: bool
    stalled: bool
    conflict: bool
    mode: str  # "say" | "think"

    @property
    def needs_deep(self) -> bool:
        return self.mode == "think"


def _hit(text: str, words: tuple[str, ...]) -> bool:
    low = text.lower()
    return any(word in low for word in words)


def length_budget(text: str, willingness: float = 0.85) -> int:
    """Short by default; long only when the question actually asks for depth."""
    low = text.lower()
    wants_depth = any(word in low for word in LONG_INTENT) or "?" in low and len(text) > 60
    base = 260 if wants_depth else 70
    if willingness < 0.35:
        return 25
    if willingness < 0.6:
        return min(base, 60)
    return base


def classify(text: str) -> Reflex:
    down = _hit(text, DOWN_WORDS)
    stalled = _hit(text, STALL_WORDS)
    conflict = _hit(text, CONFLICT_WORDS)
    work = _hit(text, WORK_WORDS)
    # A hard question or an explicit task needs the brain; feelings never do.
    mode = "think" if work else "say"
    return Reflex(down=down, stalled=stalled, conflict=conflict, mode=mode)
