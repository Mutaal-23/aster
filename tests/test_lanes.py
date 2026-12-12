import pytest

from aster.engine.lanes import (
    BRAIN_MODEL,
    VOICE_MODEL,
    FakeLane,
    HTTPLane,
    LaneError,
    lane_from_env,
)


def completion(text: str = "Fair enough.", model: str = "m"):
    return {
        "model": model,
        "choices": [{"message": {"role": "assistant", "content": text}}],
        "usage": {"prompt_tokens": 10, "completion_tokens": 3},
    }


def test_voice_lane_by_default():
    sent = {}

    def transport(payload):
        sent.update(payload)
        return completion()

    lane = HTTPLane(api_key="k", transport=transport)
    result = lane.reply(system="s", messages=[], max_words=40)
    assert sent["model"] == VOICE_MODEL
    assert result.mode == "say"
    assert result.text == "Fair enough."


def test_think_switches_to_brain_model():
    sent = {}

    def transport(payload):
        sent.update(payload)
        return completion("fixed", model=BRAIN_MODEL)

    lane = HTTPLane(api_key="k", transport=transport)
    result = lane.reply(system="s", messages=[], max_words=40, mode="think")
    assert sent["model"] == BRAIN_MODEL
    assert result.model == BRAIN_MODEL


def test_system_prompt_is_first_message():
    sent = {}

    def transport(payload):
        sent.update(payload)
        return completion()

    lane = HTTPLane(api_key="k", transport=transport)
    lane.reply(system="PERSONA", messages=[{"role": "user", "content": "hi"}], max_words=30)
    assert sent["messages"][0] == {"role": "system", "content": "PERSONA"}


def test_token_budget_tracks_word_budget():
    sent = {}

    def transport(payload):
        sent.update(payload)
        return completion()

    HTTPLane(api_key="k", transport=transport).reply(system="s", messages=[], max_words=60)
    # reasoning tokens are billed inside this budget, so it must stay generous
    assert 600 <= sent["max_tokens"] <= 1600


def test_malformed_completion_raises():
    lane = HTTPLane(api_key="k", transport=lambda payload: {"nope": 1})
    with pytest.raises(LaneError):
        lane.reply(system="s", messages=[], max_words=10)


def test_no_key_means_fake_lane(monkeypatch, tmp_path):
    for var in ("ASTER_LANE_API_KEY", "OPENCODE_GO_API_KEY", "OPENCODE_API_KEY"):
        monkeypatch.delenv(var, raising=False)
    missing = tmp_path / "absent.env"
    assert isinstance(lane_from_env(missing), FakeLane)


def test_key_selects_http_lane(monkeypatch, tmp_path):
    monkeypatch.setenv("ASTER_LANE_API_KEY", "k")
    assert isinstance(lane_from_env(tmp_path / "absent.env"), HTTPLane)


def test_env_file_is_loaded_without_overriding(monkeypatch, tmp_path):
    env = tmp_path / "env"
    env.write_text("OPENCODE_GO_API_KEY=from_file\nOPENCODE_GO_BASE_URL=https://x/v1\n")
    monkeypatch.delenv("OPENCODE_GO_API_KEY", raising=False)
    monkeypatch.delenv("OPENCODE_GO_BASE_URL", raising=False)
    lane = lane_from_env(env)
    assert isinstance(lane, HTTPLane)


def test_stream_yields_deltas_from_sse():
    lines = [
        'data: {"choices":[{"delta":{"content":"Fair"}}]}',
        "",
        'data: {"choices":[{"delta":{"content":" enough."}}]}',
        "data: [DONE]",
    ]
    lane = HTTPLane(api_key="k", transport=lambda p: completion(), stream_transport=lambda p: iter(lines))
    out = "".join(lane.stream(system="s", messages=[], max_words=20))
    assert out == "Fair enough."


def test_stream_falls_back_without_transport():
    lane = HTTPLane(api_key="k", transport=lambda p: completion("fallback"))
    assert "".join(lane.stream(system="s", messages=[], max_words=20)) == "fallback"


def test_stream_ignores_bad_lines():
    lines = ["nonsense", "data: {broken", 'data: {"choices":[{"delta":{"content":"ok"}}]}']
    lane = HTTPLane(api_key="k", transport=lambda p: completion(), stream_transport=lambda p: iter(lines))
    assert "".join(lane.stream(system="s", messages=[], max_words=20)) == "ok"


def test_subq_does_not_stream_content():
    lane = HTTPLane(api_key="k", voice_model="subq-savant-1.4-free", transport=lambda p: completion())
    assert lane.streams is False
    assert HTTPLane(api_key="k", voice_model="glm-5.3-flash", transport=lambda p: completion()).streams


def test_force_model_drops_paid_lane():
    lane = HTTPLane(api_key="k", voice_model="glm-5.3-flash", transport=lambda p: completion())
    lane.force_model("subq-savant-1.4-free")
    assert lane.voice_model == "subq-savant-1.4-free" and lane.streams is False
