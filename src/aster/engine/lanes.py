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
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

VOICE_MODEL = "subq-savant-1.4-free"
PAID_FALLBACK = "glm-5.3-flash"
FREE_FALLBACK = VOICE_MODEL
# USD per million tokens (input, output) — used only to estimate streamed turns
PRICES = {
    "glm-5.3-flash": (0.15, 0.50),
    "deepseek-v4.1-flash": (0.15, 0.60),
    "minimax-m3.1-flash": (0.15, 0.60),
}
BRAIN_MODEL = "deepseek-v4.1-flash"
DEFAULT_BASE_URL = "https://opencode.ai/zen/go/v1"
ENV_FILE = Path.home() / ".config" / "aster" / "env"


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
StreamTransport = Callable[[dict[str, Any]], Any]


def _urllib_transport(
    base_url: str, api_key: str, timeout: float, session_id: str = ""
) -> Transport:
    def send(payload: dict[str, Any]) -> dict[str, Any]:
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": "aster/0.1 (python-urllib)",
        }
        if session_id:
            headers["x-opencode-session"] = session_id
        request = urllib.request.Request(
            f"{base_url.rstrip('/')}/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers=headers,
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


def _urllib_stream(base_url: str, api_key: str, timeout: float, session_id: str = ""):
    def lines(payload: dict[str, Any]):
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "Accept": "text/event-stream",
            "User-Agent": "aster/0.1 (python-urllib)",
        }
        if session_id:
            headers["x-opencode-session"] = session_id
        request = urllib.request.Request(
            f"{base_url.rstrip('/')}/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        try:
            response = urllib.request.urlopen(request, timeout=timeout)
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", "replace")[:300]
            raise LaneError(f"HTTP {exc.code}: {detail}") from exc
        except (urllib.error.URLError, TimeoutError) as exc:
            raise LaneError(f"lane unreachable: {exc}") from exc
        with response:
            for raw in response:
                yield raw.decode("utf-8", "replace")
    return lines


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
        session_id: str | None = None,
        stream_transport: StreamTransport | None = None,
    ) -> None:
        self.api_key = api_key
        self.voice_model = voice_model
        self.brain_model = brain_model
        self.session_id = session_id or uuid.uuid4().hex
        self.transport = transport or _urllib_transport(
            base_url, api_key, timeout, self.session_id
        )
        self.voice_model = voice_model
        self.streams = "subq" not in voice_model
        self.stream_transport = stream_transport or (
            _urllib_stream(base_url, api_key, timeout, self.session_id) if transport is None else None
        )

    def reply(
        self, *, system: str, messages: list[dict[str, str]], max_words: int, mode: str = "say"
    ) -> LaneResult:
        model = self.brain_model if mode == "think" else self.voice_model
        data = self.transport(self._payload(system, messages, max_words, mode))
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

    def force_model(self, name: str) -> None:
        """Used by the spend guard: no key, no choice."""
        self.voice_model = name
        self.streams = "subq" not in name

    def _payload(
        self, system: str, messages: list[dict[str, str]], max_words: int, mode: str
    ) -> dict[str, Any]:
        model = self.brain_model if mode == "think" else self.voice_model
        payload: dict[str, Any] = {
            "model": model,
            "messages": [{"role": "system", "content": system}, *messages],
            "temperature": 0.85,
            "top_p": 0.9,
            # reasoning tokens count toward this budget; too small a budget
            # produces an empty answer (measured: subq always thinks)
            "max_tokens": max(700, min(1600, int(max_words * 6))),
        }
        if mode == "think":
            payload["reasoning_effort"] = "low"
        return payload

    # streaming ------------------------------------------------------------
    def stream(
        self, *, system: str, messages: list[dict[str, str]], max_words: int, mode: str = "say"
    ):
        """Yield text deltas. Falls back to one delta when streaming is unavailable."""
        payload = self._payload(system, messages, max_words, mode)
        payload["stream"] = True
        if self.stream_transport is None:
            yield self.reply(system=system, messages=messages, max_words=max_words, mode=mode).text
            return
        for raw in self.stream_transport(payload):
            line = raw.strip()
            if not line or not line.startswith("data:"):
                continue
            data = line[5:].strip()
            if data == "[DONE]":
                break
            try:
                chunk = json.loads(data)
            except ValueError:
                continue
            try:
                delta = chunk["choices"][0].get("delta", {}).get("content")
            except (KeyError, IndexError, TypeError):
                continue
            if delta:
                yield delta


def load_env_file(path: str | Path | None = None) -> None:
    """Read key=value pairs without overriding the real environment."""
    file = Path(path) if path is not None else ENV_FILE
    if not file.exists():
        return
    for raw in file.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip())


def lane_from_env(env_file: str | Path | None = None) -> Lane:
    """Configured lane if a key exists, otherwise a fake one."""
    load_env_file(env_file)
    key = (
        os.environ.get("ASTER_LANE_API_KEY")
        or os.environ.get("OPENCODE_GO_API_KEY")
        or os.environ.get("OPENCODE_API_KEY")
    )
    if not key:
        return FakeLane()
    return HTTPLane(
        api_key=key,
        base_url=(
            os.environ.get("ASTER_LANE_BASE_URL")
            or os.environ.get("OPENCODE_GO_BASE_URL")
            or DEFAULT_BASE_URL
        ),
        voice_model=os.environ.get("ASTER_VOICE_MODEL", VOICE_MODEL),
        brain_model=os.environ.get("ASTER_BRAIN_MODEL", BRAIN_MODEL),
    )
