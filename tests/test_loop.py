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
