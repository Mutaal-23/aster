"""Prompt assembly. Everything the model sees is built here, not in callers.

Order matters: identity first, then situation, then facts, then the active goal,
then the hard rules last (closest to generation) — see D-015.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .state import Mood

HARD_RULES = (
    "Never say: 'As an AI', 'I'm here to help', \"Let's dive in\", 'Great question', "
    "'It's important to remember'. No bullet lists in chat. No repeated apologies: "
    "if you got something wrong, say what you'll fix and fix it. "
    "Length follows the moment: one or two lines for chat, no padding; go long only "
    "when he asks for ideas, an explanation or a plan — and stop when the point is made."
)


@dataclass
class PromptContext:
    persona_card: str = ""
    mood: Mood | None = None
    facts: dict[str, str] = field(default_factory=dict)
    tasks: list[dict] = field(default_factory=list)
    recall: list[str] = field(default_factory=list)
    tools: list[dict] = field(default_factory=list)
    scene: str = ""
    max_words: int = 120


def system_block(ctx: PromptContext) -> str:
    parts: list[str] = []
    if ctx.persona_card:
        parts.append(ctx.persona_card.strip())

    situation: list[str] = []
    if ctx.mood is not None:
        situation.append(f"[state] {ctx.mood.describe()}")
    if ctx.scene:
        situation.append(f"[now] {ctx.scene}")
    if ctx.max_words:
        situation.append(f"[budget] about {ctx.max_words} words")
    if situation:
        parts.append("\n".join(situation))

    if ctx.facts:
        lines = "\n".join(f"- {k}: {v}" for k, v in list(ctx.facts.items())[:20])
        parts.append(f"[what you know about him]\n{lines}")

    if ctx.tools:
        lines = "\n".join(
            f"- {t['name']}({', '.join(t.get('args', []))}) — {t['description']}"
            for t in ctx.tools[:12]
        )
        parts.append(
            "[tools]\n" + lines + "\n"
            "To use one, reply with only a JSON object: "
            '{"tool": "name", "args": {...}}. Otherwise answer normally.'
        )

    if ctx.recall:
        lines = "\n".join(f"- {r}" for r in ctx.recall[:5])
        parts.append(f"[you remember]\n{lines}")

    if ctx.tasks:
        lines = "\n".join(f"- {t['goal']} (next: {t['next_step'] or '—'})" for t in ctx.tasks[:5])
        parts.append(f"[open work]\n{lines}")

    parts.append(HARD_RULES)
    return "\n\n".join(parts)


def build_messages(
    history: list[dict[str, str]], user_text: str
) -> list[dict[str, str]]:
    messages = [
        {"role": m["role"], "content": m["text"]} if "text" in m else dict(m)
        for m in history
    ]
    if not messages or messages[-1].get("content") != user_text:
        messages.append({"role": "user", "content": user_text})
    return messages
