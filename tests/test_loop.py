from aster.engine.loop import Engine, FakeLane
from aster.engine.state import BASELINE
from aster.engine.store import Store


def make_engine(tmp_path, canned="Fair enough."):
    return Engine(store=Store(tmp_path / "aster.db"), lane=FakeLane(canned))


def test_turn_stores_both_messages(tmp_path):
    engine = make_engine(tmp_path)
    reply = engine.respond("hey")
    rows = engine.store.recent_messages("main")
    assert [r["role"] for r in rows] == ["user", "assistant"]
    assert rows[0]["text"] == "hey"
    assert rows[1]["text"] == reply


def test_editor_runs_on_lane_output(tmp_path):
    engine = make_engine(tmp_path, canned="As an AI, I'd be happy to help.")
    reply = engine.respond("what's up")
    assert "as an ai" not in reply.lower()


def test_rough_day_lowers_valence(tmp_path):
    engine = make_engine(tmp_path)
    before = engine.state.mood.valence
    engine.respond("honestly today was exhausting and i'm drained")
    assert engine.state.mood.valence < before
    assert engine.state.mood.valence < BASELINE["valence"] + 0.2


def test_mood_is_persisted(tmp_path):
    engine = make_engine(tmp_path)
    engine.respond("rough day, completely exhausted")
    saved = engine.store.get_meta("mood")
    assert saved and "valence" in saved

    reloaded = Engine(store=engine.store, lane=FakeLane())
    assert abs(reloaded.state.mood.valence - engine.state.mood.valence) < 1e-6


def test_empty_reply_logs_a_miss(tmp_path):
    engine = make_engine(tmp_path, canned="I'm so sorry.")
    engine.respond("hi")
    assert engine.store.misses()


def test_initiative_needs_open_work(tmp_path):
    engine = make_engine(tmp_path)
    assert engine.initiate() is None


def test_initiative_speaks_when_a_task_is_open(tmp_path):
    engine = make_engine(tmp_path, canned="Still stuck on the migration?")
    engine.store.add_task("ship prototype", "wire the lane")
    result = engine.initiate()
    assert result is not None
    assert result.mode == "initiative"
    rows = engine.store.recent_messages("main")
    assert rows[-1]["role"] == "assistant"
    assert "migration" in rows[-1]["text"]


class SequenceLane:
    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = 0

    def reply(self, *, system, messages, max_words, mode="say"):
        from aster.engine.lanes import LaneResult

        self.calls += 1
        text = self.replies.pop(0) if self.replies else "…"
        return LaneResult(text=text, model="seq", mode=mode)


def test_tool_round_runs_and_feeds_result_back(tmp_path):
    from aster.engine.tools import build_gate

    store = Store(tmp_path / "aster.db")
    lane = SequenceLane(['{"tool": "system.status", "args": {}}', "All systems fine."])
    engine = Engine(store=store, lane=lane, gate=build_gate(store))
    text = engine.respond("what's your status")
    assert lane.calls == 2
    assert text == "All systems fine."


def test_approval_stops_the_turn(tmp_path):
    from aster.engine.tools import build_gate

    store = Store(tmp_path / "aster.db")
    lane = SequenceLane(['{"tool": "memory.remember", "args": {"key": "editor", "value": "nvim"}}'])
    engine = Engine(store=store, lane=lane, gate=build_gate(store))
    text = engine.respond("remember my editor is nvim")
    assert "okay" in text.lower()
    assert engine.pending
    store.close()


def test_approve_runs_the_bound_tool(tmp_path):
    from aster.engine.tools import build_gate

    store = Store(tmp_path / "aster.db")
    lane = SequenceLane(
        ['{"tool": "memory.remember", "args": {"key": "editor", "value": "nvim"}}', "Saved."]
    )
    engine = Engine(store=store, lane=lane, gate=build_gate(store))
    engine.respond("remember my editor is nvim")
    approval_id = next(iter(engine.pending))
    result = engine.approve(approval_id)
    assert result is not None
    assert store.facts().get("editor") == "nvim"
    store.close()


class PaidLane:
    def __init__(self, model="glm-5.3-flash"):
        self.voice_model = model
        self.forced = []

    def force_model(self, name):
        self.forced.append(name)
        self.voice_model = name

    def reply(self, *, system, messages, max_words, mode="say"):
        from aster.engine.lanes import LaneResult

        return LaneResult(text="ok", model=self.voice_model,
                          usage={"opencode": {"list_cost": 0.0002, "tokens": {"input": 50, "output": 10}}})


def test_daily_cap_forces_the_free_lane(tmp_path):
    from aster.engine.lanes import FREE_FALLBACK

    store = Store(tmp_path / "aster.db")
    lane = PaidLane()
    engine = Engine(store=store, lane=lane)
    engine.daily_cap = 0.0
    engine.respond("hey")
    assert lane.forced and lane.voice_model == FREE_FALLBACK
    store.close()


def test_usage_is_recorded_per_turn(tmp_path):
    store = Store(tmp_path / "aster.db")
    engine = Engine(store=store, lane=PaidLane())
    engine.respond("hey")
    assert store.spend_today() > 0
    store.close()


def test_model_selection_is_cost_aware(tmp_path):
    from aster.engine.lanes import BRAIN_MODEL, FREE_FALLBACK, PAID_FALLBACK

    lane = PaidLane()
    engine = Engine(store=Store(tmp_path / "aster.db"), lane=lane)
    engine._select_model("say", 70)
    assert lane.voice_model == FREE_FALLBACK
    engine._select_model("say", 260)
    assert lane.voice_model == FREE_FALLBACK
    engine._select_model("think", 70)
    assert lane.voice_model == BRAIN_MODEL


class FlakyLane(PaidLane):
    def __init__(self, fail_times=1):
        super().__init__("subq-savant-1.4-free")
        self.fail_times = fail_times

    def reply(self, *, system, messages, max_words, mode="say"):
        from aster.engine.lanes import LaneError, LaneResult

        if self.fail_times > 0:
            self.fail_times -= 1
            raise LaneError("free lane down")
        return LaneResult(text="paid answer", model=self.voice_model)


def test_free_lane_failure_falls_back_to_paid(tmp_path):
    from aster.engine.lanes import PAID_FALLBACK

    lane = FlakyLane()
    engine = Engine(store=Store(tmp_path / "aster.db"), lane=lane)
    text = engine.respond("hey")
    assert text == "paid answer"
    assert lane.voice_model == PAID_FALLBACK
