"""Model lanes. OpenAI-compatible HTTP, one place that spends quota (D-013).

Defaults to the free voice lane; the reasoning lane is only used when the reflex
layer classifies a turn as `think`. With no configuration the lane stays fake, so
nothing spends money by accident.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Protocol

VOICE_MODEL = "opencode-go/subq-savant-1.4-free"
BRAIN_MODEL = "opencode-go/deepseek-v4.1-flash"
DEFAULT_BASE_URL = "https://opencode.ai/api/v1"


class LaneError(RuntimeError):
    pass


@dataclass
class LaneResult:
    text: str
    model: str
    mode: str = "say"
    usage: dict[str, Any] = field(default_factory=dict)


class Lane(Protocol):
    def reply(
        self, *, system: str, messages: list[dict[str, str]], max_words: int, mode: str = "say"
    ) -> LaneResult: ...


class FakeLane:
    """Deterministic stand-in: tests and the offline shell."""

    def __init__(self, canned: str = "Fair enough.", model: str = "fake") -> None:
        self.canned = canned
        self.model = model

    def reply(
        self, *, system: str, messages: list[dict[str, str]], max_words: int, mode: str = "say"
    ) -> LaneResult:
        return LaneResult(text=self.canned, model=self.model, mode=mode)


Transport = Callable[[dict[str, Any]], dict[str, Any]]


def _urllib_transport(base_url: str, api_key: str, timeout: float) -> Transport:
    def send(payload: dict[str, Any]) -> dict[str, Any]:
        request = urllib.request.Request(
            f"{base_url.rstrip('/')}/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", "replace")[:300]
            raise LaneError(f"HTTP {exc.code}: {detail}") from exc
        except (urllib.error.URLError, TimeoutError) as exc:
            raise LaneError(f"lane unreachable: {exc}") from exc

    return send


class HTTPLane:
    """One OpenAI-compatible endpoint. Non-streaming for now; streaming lands with voice."""

    def __init__(
        self,
        *,
        api_key: str,
        base_url: str = DEFAULT_BASE_URL,
        voice_model: str = VOICE_MODEL,
        brain_model: str = BRAIN_MODEL,
        timeout: float = 60.0,
        transport: Transport | None = None,
    ) -> None:
        self.api_key = api_key
        self.voice_model = voice_model
        self.brain_model = brain_model
        self.transport = transport or _urllib_transport(base_url, api_key, timeout)

    def reply(
        self, *, system: str, messages: list[dict[str, str]], max_words: int, mode: str = "say"
    ) -> LaneResult:
        model = self.brain_model if mode == "think" else self.voice_model
        payload: dict[str, Any] = {
            "model": model,
            "messages": [{"role": "system", "content": system}, *messages],
            "temperature": 0.85,
            "top_p": 0.9,
            "max_tokens": max(64, min(900, int(max_words * 2.2))),
        }
        data = self.transport(payload)
        try:
            text = data["choices"][0]["message"]["content"] or ""
        except (KeyError, IndexError, TypeError) as exc:
            raise LaneError("malformed completion") from exc
        return LaneResult(
            text=text.strip(),
            model=str(data.get("model", model)),
            mode=mode,
            usage=data.get("usage") or {},
        )


def lane_from_env() -> Lane:
    """Configured lane if a key exists, otherwise a fake one."""
    key = os.environ.get("ASTER_LANE_API_KEY") or os.environ.get("OPENCODE_API_KEY")
    if not key:
        return FakeLane()
    return HTTPLane(
        api_key=key,
        base_url=os.environ.get("ASTER_LANE_BASE_URL", DEFAULT_BASE_URL),
        voice_model=os.environ.get("ASTER_VOICE_MODEL", VOICE_MODEL),
        brain_model=os.environ.get("ASTER_BRAIN_MODEL", BRAIN_MODEL),
    )
