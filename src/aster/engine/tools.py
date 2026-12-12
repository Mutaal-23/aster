"""Tool registry and approval gate (D-008).

Reads run free; anything that mutates or reaches the network asks first. The
gate is deterministic and never calls a model. Approvals bind the exact
arguments by hash and are consumed once.
"""

from __future__ import annotations

import hashlib
import json
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from .store import Store


class ToolError(RuntimeError):
    pass


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    permissions: tuple[str, ...]
    requires_approval: bool
    handler: Callable[..., Any]
    required: tuple[str, ...] = field(default_factory=tuple)


def _digest(name: str, args: dict[str, Any]) -> str:
    payload = json.dumps({"name": name, "args": args}, sort_keys=True, default=str)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


class ToolGate:
    def __init__(self, store: Store) -> None:
        self.store = store
        self.tools: dict[str, ToolSpec] = {}

    def register(self, spec: ToolSpec) -> None:
        self.tools[spec.name] = spec

    def describe(self) -> list[dict[str, Any]]:
        return [
            {
                "name": t.name,
                "description": t.description,
                "permissions": list(t.permissions),
                "approval": t.requires_approval,
            }
            for t in self.tools.values()
        ]

    # approvals ------------------------------------------------------------
    def _approval_key(self, approval_id: str) -> str:
        return f"approval:{approval_id}"

    def create_approval(self, name: str, args: dict[str, Any], session_id: str) -> str:
        approval_id = f"ap_{int(time.time() * 1000)}_{abs(hash(name)) % 10000}"
        record = {
            "tool": name,
            "args": args,
            "digest": _digest(name, args),
            "session_id": session_id,
            "status": "pending",
            "created": time.time(),
        }
        self.store.set_meta(self._approval_key(approval_id), json.dumps(record))
        self.store.log("approval", f"requested {name}")
        return approval_id

    def resolve(self, approval_id: str, approve: bool) -> dict[str, Any]:
        raw = self.store.get_meta(self._approval_key(approval_id))
        if not raw:
            raise ToolError("unknown approval")
        record = json.loads(raw)
        if record["status"] != "pending":
            raise ToolError("approval already used")
        record["status"] = "approved" if approve else "denied"
        self.store.set_meta(self._approval_key(approval_id), json.dumps(record))
        self.store.log("approval", f"{record['status']} {record['tool']}")
        return record

    def execute_approved(self, approval_id: str, name: str, args: dict[str, Any]) -> dict[str, Any]:
        raw = self.store.get_meta(self._approval_key(approval_id))
        if not raw:
            raise ToolError("unknown approval")
        record = json.loads(raw)
        if record["status"] != "approved":
            raise ToolError("not approved")
        if record["tool"] != name or record["digest"] != _digest(name, args):
            raise ToolError("arguments do not match the approved call")
        record["status"] = "consumed"
        self.store.set_meta(self._approval_key(approval_id), json.dumps(record))
        return self._run(name, args)

    # execution ------------------------------------------------------------
    def _run(self, name: str, args: dict[str, Any]) -> dict[str, Any]:
        spec = self.tools[name]
        missing = [k for k in spec.required if k not in args]
        if missing:
            raise ToolError(f"missing required argument(s): {', '.join(missing)}")
        started = time.perf_counter()
        try:
            value = spec.handler(**args)
        except Exception as exc:  # tool failures are results, not crashes
            self.store.log("tool_error", f"{name}: {exc}")
            return {"status": "error", "tool": name, "error": str(exc)}
        ms = int((time.perf_counter() - started) * 1000)
        self.store.log("tool", f"{name} {ms}ms")
        return {"status": "ok", "tool": name, "result": value, "ms": ms}

    def call(
        self,
        name: str,
        args: dict[str, Any] | None = None,
        *,
        session_id: str = "main",
        approval_id: str | None = None,
    ) -> dict[str, Any]:
        args = args or {}
        spec = self.tools.get(name)
        if spec is None:
            return {"status": "error", "error": f"unknown tool: {name}"}
        if approval_id:
            try:
                return self.execute_approved(approval_id, name, args)
            except ToolError as exc:
                return {"status": "error", "error": str(exc)}
        if spec.requires_approval:
            approval = self.create_approval(name, args, session_id)
            return {"status": "pending", "tool": name, "approval_id": approval}
        try:
            return self._run(name, args)
        except ToolError as exc:
            return {"status": "error", "error": str(exc)}


# -- builtin tools ---------------------------------------------------------
def build_gate(store: Store, *, lane_model: str = "", voice_model: str = "") -> ToolGate:
    gate = ToolGate(store)

    def system_status() -> dict[str, Any]:
        return {
            "version": "0.1.0",
            "lane": lane_model or "unknown",
            "voice": voice_model or "unknown",
            "facts": len(store.facts()),
            "open_tasks": len(store.open_tasks()),
            "misses": len(store.misses()),
        }

    def time_now() -> dict[str, Any]:
        return {"epoch": time.time(), "iso": time.strftime("%Y-%m-%dT%H:%M:%S%z")}

    def remember(key: str, value: str) -> dict[str, Any]:
        store.remember(key, value, source="tool")
        return {"remembered": key}

    def recall(query: str) -> dict[str, Any]:
        return {"matches": store.recall(query)}

    gate.register(
        ToolSpec("system.status", "Report readiness and counters", ("read",), False, system_status)
    )
    gate.register(
        ToolSpec("time.now", "Current local time", ("read",), False, time_now)
    )
    gate.register(
        ToolSpec(
            "memory.remember",
            "Store one fact about the owner",
            ("change",),
            True,
            remember,
            required=("key", "value"),
        )
    )
    gate.register(
        ToolSpec(
            "memory.recall",
            "Search remembered notes",
            ("read",),
            False,
            recall,
            required=("query",),
        )
    )
    return gate
