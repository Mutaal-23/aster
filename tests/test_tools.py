from aster.engine.store import Store
from aster.engine.tools import ToolError, build_gate


def test_read_tools_run_without_approval(tmp_path):
    gate = build_gate(Store(tmp_path / "a.db"))
    result = gate.call("system.status")
    assert result["status"] == "ok"
    assert "version" in result["result"]


def test_mutation_needs_approval_and_runs_once(tmp_path):
    gate = build_gate(Store(tmp_path / "a.db"))
    pending = gate.call("memory.remember", {"key": "editor", "value": "nvim"})
    assert pending["status"] == "pending"

    approval_id = pending["approval_id"]
    gate.resolve(approval_id, approve=True)
    done = gate.call(
        "memory.remember",
        {"key": "editor", "value": "nvim"},
        approval_id=approval_id,
    )
    assert done["status"] == "ok"

    replay = gate.call(
        "memory.remember", {"key": "editor", "value": "nvim"}, approval_id=approval_id
    )
    assert replay["status"] == "error"


def test_arguments_are_bound_to_the_approval(tmp_path):
    gate = build_gate(Store(tmp_path / "a.db"))
    pending = gate.call("memory.remember", {"key": "editor", "value": "nvim"})
    gate.resolve(pending["approval_id"], approve=True)
    swapped = gate.call(
        "memory.remember",
        {"key": "editor", "value": "emacs"},
        approval_id=pending["approval_id"],
    )
    assert swapped["status"] == "error"


def test_denied_approval_cannot_run(tmp_path):
    gate = build_gate(Store(tmp_path / "a.db"))
    pending = gate.call("memory.remember", {"key": "x", "value": "y"})
    gate.resolve(pending["approval_id"], approve=False)
    result = gate.call(
        "memory.remember", {"key": "x", "value": "y"}, approval_id=pending["approval_id"]
    )
    assert result["status"] == "error"


def test_unknown_tool_and_missing_args(tmp_path):
    gate = build_gate(Store(tmp_path / "a.db"))
    assert gate.call("nope")["status"] == "error"
    assert gate.call("memory.recall", {})["status"] == "error"


def test_tool_errors_are_results(tmp_path):
    store = Store(tmp_path / "a.db")

    def boom(**kwargs):
        raise RuntimeError("exploded")

    from aster.engine.tools import ToolSpec

    gate = build_gate(store)
    gate.register(ToolSpec("boom", "fails", ("read",), False, boom))
    assert gate.call("boom")["status"] == "error"


def test_unknown_approval_rejected(tmp_path):
    gate = build_gate(Store(tmp_path / "a.db"))
    try:
        gate.resolve("ap_missing", approve=True)
    except ToolError:
        pass
    else:
        raise AssertionError("expected ToolError")
