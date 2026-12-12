from aster.engine.state import BASELINE, Mood, StateEngine


def test_appraisal_moves_mood_and_stays_bounded():
    s = StateEngine()
    for _ in range(20):
        s.appraise(down=True, conflict=True)
    m = s.mood
    assert -1.0 <= m.valence <= 1.0
    assert 0.0 <= m.arousal <= 1.0
    assert 0.05 <= m.willingness <= 1.0
    assert m.valence < BASELINE["valence"]


def test_decay_returns_toward_baseline():
    s = StateEngine(Mood(valence=-0.8, energy=0.1, willingness=0.2))
    s.decay(180)
    assert s.mood.valence > -0.8
    assert s.mood.energy > 0.1
    assert abs(s.mood.valence - BASELINE["valence"]) < 0.6


def test_low_willingness_shortens_budget():
    s = StateEngine(Mood(willingness=0.2))
    assert s.length_budget() == 25
    s.mood.willingness = 0.9
    assert s.length_budget() == 120


def test_describe_is_compact():
    described = StateEngine().mood.describe()
    assert "tone=" in described and "willingness=" in described
    assert len(described) < 80
