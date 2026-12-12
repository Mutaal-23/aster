from aster.engine.reflex import classify


def test_feelings_stay_on_voice_lane():
    r = classify("honestly today was exhausting and i'm drained")
    assert r.down is True
    assert r.mode == "say"
    assert r.needs_deep is False


def test_work_needs_the_brain():
    r = classify("the build fails on the migration step, can you fix it")
    assert r.mode == "think"
    assert r.needs_deep is True


def test_stalling_and_conflict_detected():
    r = classify("not sure, should i keep going back to the same idea")
    assert r.stalled is True
    r = classify("you're being annoying and useless")
    assert r.conflict is True


def test_plain_chat_is_say():
    assert classify("hey").mode == "say"


def test_budget_is_short_for_chat():
    from aster.engine.reflex import length_budget

    assert length_budget("hey") <= 70
    assert length_budget("how was your day") <= 70


def test_budget_expands_when_depth_is_asked_for():
    from aster.engine.reflex import length_budget

    assert length_budget("got any ideas for a rag demo project") >= 200
    assert length_budget("explain how raft works") >= 200


def test_low_willingness_overrides_depth():
    from aster.engine.reflex import length_budget

    assert length_budget("explain raft in detail", willingness=0.2) == 25
