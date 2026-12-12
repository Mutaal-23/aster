"""Turn loop (D-019): reflex -> state -> lane -> editor -> store -> events."""

from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass

from .editor import edit
from .events import EventBus
from .lanes import BRAIN_MODEL, FREE_FALLBACK, PAID_FALLBACK, PRICES, FakeLane, Lane, LaneError
from .prompt import PromptContext, build_messages, system_block
from .reflex import Reflex, classify, length_budget
from .state import Mood, StateEngine
from .store import Store
from .toolcall import parse_tool_call, strip_tool_call


@dataclass
class TurnResult:
    text: str
    mode: str
    model: str
    reasons: list[str]
    latency_ms: int


class Engine:
    def __init__(
        self,
        store: Store,
        bus: EventBus | None = None,
        lane: Lane | None = None,
        state: StateEngine | None = None,
        persona_block: str = "",
        scene: str = "",
        gate=None,
    ) -> None:
        self.store = store
        self.bus = bus or EventBus()
        self.lane = lane or FakeLane()
        self.state = state or self._load_state()
        self.persona_block = persona_block
        self.scene = scene
        self.gate = gate
        self.pending: dict[str, str] = {}
        self.daily_cap = float(os.environ.get("ASTER_DAILY_CAP_USD", "0.10"))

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
    def prepare(self, text: str, session_id: str = "main") -> tuple[Reflex, str, list[dict]]:
        reflex = classify(text)
        self.state.appraise(down=reflex.down, stalled=reflex.stalled, conflict=reflex.conflict)
        max_words = length_budget(text, self.state.mood.willingness)
        ctx = PromptContext(
            persona_card=self.persona_block,
            mood=self.state.mood,
            facts=self.store.facts(),
            tasks=self.store.open_tasks(),
            recall=self.store.recall(text),
            scene=self.scene,
            max_words=max_words,
            tools=self.gate.describe() if self.gate else [],
        )
        history = self.store.recent_messages(session_id, limit=8)
        return reflex, system_block(ctx), build_messages(history, text)

    def respond(self, text: str, session_id: str = "main") -> str:
        return self.turn(text, session_id).text

    def turn(self, text: str, session_id: str = "main") -> TurnResult:
        started = time.perf_counter()
        self.bus.emit("turn.started", session_id, text=text)

        reflex, system, messages = self.prepare(text, session_id)
        self.store.add_message(session_id, "user", text)
        self.bus.emit("turn.status", session_id, stage="thinking", mode=reflex.mode)

        self._guard_spend()
        self._select_model(reflex.mode, length_budget(text, self.state.mood.willingness))
        model = "error"
        raw = ""
        first_token_ms: int | None = None
        try:
            if hasattr(self.lane, "stream") and getattr(self.lane, "streams", True):
                chunks: list[str] = []
                for delta in self.lane.stream(  # type: ignore[attr-defined]
                    system=system,
                    messages=messages,
                    max_words=length_budget(text, self.state.mood.willingness),
                    mode=reflex.mode,
                ):
                    if first_token_ms is None:
                        first_token_ms = int((time.perf_counter() - started) * 1000)
                    chunks.append(delta)
                    self.bus.emit("turn.token", session_id, text=delta)
                raw = "".join(chunks).strip()
                model = getattr(self.lane, "voice_model", "stream")
                self._record_estimate(system, messages, raw, model)
                if not raw:
                    # the model spent its budget thinking and emitted nothing
                    self.store.log("miss", "empty stream, retrying once")
                    retry = self.lane.reply(
                        system=system,
                        messages=messages,
                        max_words=max(200, self.state.length_budget()),
                        mode=reflex.mode,
                    )
                    raw, model = retry.text, retry.model
            else:
                result = self.lane.reply(
                    system=system,
                    messages=messages,
                    max_words=length_budget(text, self.state.mood.willingness),
                    mode=reflex.mode,
                )
                raw, model = result.text, result.model
                self._record_usage(result)
        except LaneError as exc:
            self.store.log("lane_error", str(exc)[:200])
            # free lane unavailable: borrow the paid one so the turn still lands
            if hasattr(self.lane, "force_model") and getattr(self.lane, "voice_model", "") == FREE_FALLBACK:
                self.lane.force_model(PAID_FALLBACK)
                try:
                    retry = self.lane.reply(
                        system=system,
                        messages=messages,
                        max_words=length_budget(text, self.state.mood.willingness),
                        mode=reflex.mode,
                    )
                    raw, model = retry.text, retry.model
                    self._record_usage(retry)
                except LaneError:
                    raw, model = "…my connection just dropped. Say that again?", "error"
            else:
                raw, model = "…my connection just dropped. Say that again?", "error"

        raw = self._maybe_tool(raw, session_id, reflex.mode, text)

        edited = edit(raw, max_words=length_budget(text, self.state.mood.willingness))
        if edited.reasons:
            self.store.log("edit", ",".join(edited.reasons))
        if not edited.text:
            self.store.log("miss", "empty reply after editing")
            edited.text = "…hm."

        self.store.add_message(session_id, "assistant", edited.text, model=model, mode=reflex.mode)
        self.save_state()

        latency_ms = int((time.perf_counter() - started) * 1000)
        self.bus.emit(
            "turn.ended",
            session_id,
            text=edited.text,
            model=model,
            mode=reflex.mode,
            latency_ms=latency_ms,
            first_token_ms=first_token_ms,
        )
        return TurnResult(edited.text, reflex.mode, model, edited.reasons, latency_ms)

    # spend guard -----------------------------------------------------------
    def _guard_spend(self) -> None:
        """Past the daily cap, the free lane is the only lane."""
        spent = self.store.spend_today()
        if spent >= self.daily_cap and hasattr(self.lane, "force_model"):
            if getattr(self.lane, "voice_model", "") != FREE_FALLBACK:
                self.lane.force_model(FREE_FALLBACK)
                self.store.log("cost", f"cap hit ({spent:.4f}), forcing {FREE_FALLBACK}")

    def _select_model(self, mode: str, budget: int) -> None:
        """Free lane for chat, paid only where it pays for itself.

        Measured: short free turns cost 0 and take ~2 s; long answers and
        reasoning on the free model take 6-10 s because it thinks first.
        """
        if not hasattr(self.lane, "force_model"):
            return
        # Free is the default for every chat turn, however long. Paid only when
        # the free lane is unavailable (handled in the failure path).
        if mode == "think":
            self.lane.force_model(BRAIN_MODEL)
        else:
            self.lane.force_model(FREE_FALLBACK)

    def _record_estimate(self, system: str, messages: list[dict], output: str, model: str) -> None:
        """Streamed turns carry no usage block, so estimate from characters."""
        prices = PRICES.get(model)
        if not prices:
            return
        prompt_chars = len(system) + sum(len(m.get("content", "")) for m in messages)
        tin, tout = prompt_chars // 4, max(1, len(output) // 4)
        cost = (tin * prices[0] + tout * prices[1]) / 1_000_000
        self.store.record_usage(model, tin, tout, cost, source="estimate")

    def _record_usage(self, result) -> None:
        usage = getattr(result, "usage", {}) or {}
        oc = usage.get("opencode") or {}
        cost = float(oc.get("list_cost") or usage.get("cost") or 0.0)
        tokens = oc.get("tokens") or {}
        self.store.record_usage(
            model=getattr(result, "model", "unknown"),
            input_tokens=int(tokens.get("input") or usage.get("prompt_tokens") or 0),
            output_tokens=int(tokens.get("output") or usage.get("completion_tokens") or 0),
            cost=cost,
        )

    # tools -----------------------------------------------------------------
    def _maybe_tool(self, raw: str, session_id: str, mode: str, user_text: str) -> str:
        """One tool round. Errors go back to the model; approvals stop the turn."""
        if self.gate is None or not raw:
            return raw
        call = parse_tool_call(raw)
        if call is None:
            return raw
        result = self.gate.call(call.name, call.args, session_id=session_id)
        if result.get("status") == "pending":
            approval_id = result["approval_id"]
            self.pending[approval_id] = session_id
            self.bus.emit(
                "approval.requested", session_id, tool=call.name, approval_id=approval_id
            )
            self.store.log("approval", f"waiting {call.name}")
            return f"I need your okay for {call.name}. Approval {approval_id}."
        self.store.log("tool", f"{call.name} -> {result.get('status')}")
        observation = str(result.get("result") if result.get("status") == "ok" else result.get("error"))
        messages = [
            {"role": "user", "content": user_text},
            {"role": "assistant", "content": raw[:400]},
            {"role": "user", "content": f"[tool result] {observation[:800]}"},
        ]
        try:
            follow = self.lane.reply(
                system="Answer in your own voice using the tool result. No tool calls now.",
                messages=messages,
                max_words=length_budget(user_text, self.state.mood.willingness),
                mode=mode,
            )
            return follow.text or raw
        except LaneError:
            return raw

    def approve(self, approval_id: str) -> TurnResult | None:
        """Owner said yes: run the bound tool and let her continue."""
        if self.gate is None:
            return None
        record = self.gate.resolve(approval_id, approve=True)
        session_id = self.pending.pop(approval_id, "main")
        result = self.gate.call(record["tool"], record["args"], session_id=session_id,
                                approval_id=approval_id)
        observation = str(result.get("result") if result.get("status") == "ok" else result.get("error"))
        started = time.perf_counter()
        try:
            follow = self.lane.reply(
                system="Answer in your own voice using the tool result. Be brief.",
                messages=[{"role": "user", "content": f"[tool result] {observation[:800]}"}],
                max_words=80,
                mode="say",
            )
            raw = follow.text
        except LaneError:
            raw = f"Done. {observation[:200]}"
        edited = edit(raw, max_words=120)
        self.store.add_message(session_id, "assistant", edited.text, model="tool")
        latency_ms = int((time.perf_counter() - started) * 1000)
        self.bus.emit("turn.ended", session_id, text=edited.text, model="tool",
                      mode="say", latency_ms=latency_ms)
        return TurnResult(edited.text, "say", "tool", edited.reasons, latency_ms)

    def deny(self, approval_id: str) -> None:
        if self.gate is None:
            return
        self.gate.resolve(approval_id, approve=False)
        self.pending.pop(approval_id, None)

    # initiative ------------------------------------------------------------
    def initiate(self, session_id: str = "main") -> TurnResult | None:
        """She speaks first. Only when there is real open work to refer to."""
        tasks = self.store.open_tasks()
        if not tasks:
            return None
        started = time.perf_counter()
        ctx = PromptContext(
            persona_card=self.persona_block,
            mood=self.state.mood,
            facts=self.store.facts(),
            tasks=tasks,
            recall=[],
            scene="nobody has spoken for a while; you are the one opening",
            max_words=25,
        )
        messages = [
            {
                "role": "user",
                "content": "(you are starting the conversation. one short line, nod to the open work, no greeting fluff)",
            }
        ]
        try:
            result = self.lane.reply(
                system=system_block(ctx), messages=messages, max_words=25, mode="say"
            )
            raw, model = result.text, result.model
        except LaneError as exc:
            self.store.log("lane_error", str(exc)[:200])
            return None
        edited = edit(raw, max_words=25)
        if not edited.text:
            return None
        self.store.add_message(session_id, "assistant", edited.text, model=model, mode="initiative")
        latency_ms = int((time.perf_counter() - started) * 1000)
        self.bus.emit("turn.started", session_id, text="")
        self.bus.emit("turn.ended", session_id, text=edited.text, model=model,
                      mode="initiative", latency_ms=latency_ms)
        return TurnResult(edited.text, "initiative", model, edited.reasons, latency_ms)
