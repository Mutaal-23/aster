"""Spoken-text parsing (D-017).

The model writes tags; this module turns them into something Piper can say.
Registers change pace, SFX become interjections, everything else is stripped.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

# register -> length_scale multiplier (higher = slower, more intimate)
REGISTERS: dict[str, float] = {
    "casual": 1.00,
    "polite": 1.02,
    "serious": 1.06,
    "intimate": 1.14,
    "whisper": 1.20,
}
DEFAULT_REGISTER = "casual"

_TAG_RE = re.compile(r"\[([a-z]+(?:_[a-z]+)?)\]")
_SFX_RE = re.compile(r"【\s*([^】]+?)\s*】")

# Sounds we can fake with punctuation instead of assets.
SFX_TEXT = {
    "laugh": "ha.",
    "chuckle": "hm.",
    "sigh": "…",
    "deep_breath": "…",
    "soft_hmph": "hm.",
}
_CLAUSE_RE = re.compile(r"(?<=[.!?…])\s+|(?<=[;:])\s+|\s+—\s+")


@dataclass
class ParsedText:
    text: str
    register: str = DEFAULT_REGISTER
    sfx: list[str] = field(default_factory=list)
    markdown: int = 0

    @property
    def length_scale(self) -> float:
        return REGISTERS.get(self.register, REGISTERS[DEFAULT_REGISTER])


def parse(text: str) -> ParsedText:
    sfx: list[str] = []
    register = DEFAULT_REGISTER

    def _tag(match: re.Match[str]) -> str:
        nonlocal register
        name = match.group(1)
        if name in REGISTERS:
            register = name
        return ""

    def _sfx(match: re.Match[str]) -> str:
        sfx.append(match.group(1).lower().replace(" ", "_"))
        return ""

    out = _TAG_RE.sub(_tag, text)
    out = _SFX_RE.sub(_sfx, out)
    markdown = out.count("**") // 2 + out.count("__") // 2
    out = out.replace("**", "").replace("__", "").replace("`", "")
    out = re.sub(r"^\s*[-*]\s+", "", out, flags=re.MULTILINE)
    out = re.sub(r"\s{2,}", " ", out).strip()
    return ParsedText(text=out, register=register, sfx=sfx, markdown=markdown)


def sfx_to_speech(names: list[str]) -> str:
    parts = [SFX_TEXT[n] for n in names if n in SFX_TEXT]
    return " ".join(parts)


def split_clauses(text: str, max_len: int = 140) -> list[str]:
    """Speakable chunks. Audio starts on the first clause, not the full reply."""
    text = text.strip()
    if not text:
        return []
    chunks = [c.strip() for c in _CLAUSE_RE.split(text) if c.strip()]
    out: list[str] = []
    for chunk in chunks:
        if out and len(out[-1]) + len(chunk) + 1 <= max_len:
            out[-1] = f"{out[-1]} {chunk}"
        else:
            out.append(chunk)
    # split any remaining over-long clause on commas, then hard-wrap
    final: list[str] = []
    for chunk in out:
        if len(chunk) <= max_len:
            final.append(chunk)
            continue
        parts = re.split(r"(?<=,)\s+", chunk)
        buf = ""
        for part in parts:
            if len(buf) + len(part) + 1 <= max_len:
                buf = f"{buf} {part}".strip()
            else:
                if buf:
                    final.append(buf)
                buf = part
        if buf:
            final.append(buf)
    wrapped: list[str] = []
    for chunk in final:
        if len(chunk) <= max_len:
            wrapped.append(chunk)
            continue
        line = ""
        for word in chunk.split():
            if len(line) + len(word) + 1 > max_len and line:
                wrapped.append(line)
                line = word
            else:
                line = f"{line} {word}".strip()
        if line:
            wrapped.append(line)
    return wrapped
