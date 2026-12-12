"""Deterministic post-processor. Cheap fixes for assistant-speak (D-019).

Runs after the model, before speech. No network, no model, no cost.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

# Owner-authored bans (persona/voice-card.md, section "Hard bans").
BANNED_PHRASES = (
    "as an ai",
    "as a language model",
    "i'm here to help",
    "i am here to help",
    "let's dive in",
    "lets dive in",
    "great question",
    "it's important to remember",
    "it is important to remember",
    "you've got this",
    "you got this! believe",
    "believe in yourself",
    "hope this helps",
    "let me know if you",
    "feel free to",
)

ALLOWED_EMOJI = ("👀", "💀")
_EMOJI_RE = re.compile(
    "[" + "\U0001f300-\U0001faff" + "\u2600-\u27bf" + "\u2b00-\u2bff" + "]",
    flags=re.UNICODE,
)
_APOLOGY_RE = re.compile(
    r"\b(i'?m so sorry|i am so sorry|i apologise|i apologize|sorry about that|my apologies)\b[^.!?]*[.!?]?",
    flags=re.IGNORECASE,
)
_BULLET_RE = re.compile(r"^\s*(?:[-*•]|\d+[.)])\s+", flags=re.MULTILINE)
_SENTENCE_RE = re.compile(r"(?<=[.!?])\s+")


@dataclass
class EditResult:
    text: str
    reasons: list[str] = field(default_factory=list)

    @property
    def changed(self) -> bool:
        return bool(self.reasons)


def strip_banned(text: str) -> tuple[str, list[str]]:
    reasons: list[str] = []
    out = text
    for phrase in BANNED_PHRASES:
        if phrase in out.lower():
            reasons.append(f"banned:{phrase}")
            out = re.sub(re.escape(phrase), "", out, flags=re.IGNORECASE)
    if reasons:
        out = re.sub(r"\s{2,}", " ", out).strip()
        out = re.sub(r"^[,\s]+", "", out)
    return out, reasons


def cap_emoji(text: str) -> tuple[str, list[str]]:
    reasons: list[str] = []
    kept = 0
    def _sub(match: re.Match[str]) -> str:
        nonlocal kept
        char = match.group(0)
        if char in ALLOWED_EMOJI and kept < 1:
            kept += 1
            return char
        reasons.append("emoji")
        return ""
    out = _EMOJI_RE.sub(_sub, text)
    if reasons:
        out = re.sub(r"\s{2,}", " ", out).strip()
    return out, reasons


def drop_apology(text: str) -> tuple[str, list[str]]:
    out, count = _APOLOGY_RE.subn("", text)
    if count:
        out = re.sub(r"\s{2,}", " ", out).strip()
        return out, ["apology"]
    return text, []


def flatten_bullets(text: str) -> tuple[str, list[str]]:
    if not _BULLET_RE.search(text):
        return text, []
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    joined = ", ".join(_BULLET_RE.sub("", ln) for ln in lines)
    return joined, ["bullets"]


def clamp_length(text: str, max_words: int) -> tuple[str, list[str]]:
    words = text.split()
    if len(words) <= max_words:
        return text, []
    sentences = _SENTENCE_RE.split(text.strip())
    out: list[str] = []
    count = 0
    for sentence in sentences:
        n = len(sentence.split())
        if count + n > max_words and out:
            break
        out.append(sentence)
        count += n
    result = " ".join(out).strip()
    if not result:
        result = " ".join(words[:max_words])
    return result, ["length"]


def edit(text: str, max_words: int = 120) -> EditResult:
    """Full pipeline. Order matters: bans, then shape, then length."""
    reasons: list[str] = []
    steps = (strip_banned, drop_apology, cap_emoji, flatten_bullets)
    out = text.strip()
    for step in steps:
        out, why = step(out)
        reasons.extend(why)
    out, why = clamp_length(out, max_words)
    reasons.extend(why)
    return EditResult(text=out.strip(), reasons=reasons)
