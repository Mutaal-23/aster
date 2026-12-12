"""Tool-call parsing for the turn loop.

The voice model is small, so the contract is deliberately boring: one JSON object
either bare or inside a fenced block, with a `tool` key.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any

_FENCE_RE = re.compile(r"```(?:json)?\s*(\{.*?\})\s*```", re.DOTALL)


@dataclass
class ToolCall:
    name: str
    args: dict[str, Any]


def parse_tool_call(text: str) -> ToolCall | None:
    stripped = text.strip()
    candidates: list[str] = []
    for match in _FENCE_RE.finditer(stripped):
        candidates.append(match.group(1))
    if stripped.startswith("{"):
        candidates.append(stripped)
    # last resort: the first object containing "tool"
    if not candidates:
        start = stripped.find("{")
        end = stripped.rfind("}")
        if start != -1 and end > start:
            candidates.append(stripped[start : end + 1])
    for candidate in candidates:
        try:
            data = json.loads(candidate)
        except ValueError:
            continue
        if not isinstance(data, dict):
            continue
        name = data.get("tool") or data.get("name")
        if not isinstance(name, str) or not name:
            continue
        args = data.get("args", data.get("arguments", {}))
        if isinstance(args, str):
            try:
                args = json.loads(args)
            except ValueError:
                args = {}
        if not isinstance(args, dict):
            args = {}
        return ToolCall(name=name, args=args)
    return None


def strip_tool_call(text: str) -> str:
    return _FENCE_RE.sub("", text).strip()
