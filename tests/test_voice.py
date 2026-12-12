import pytest

from aster.engine.text_tags import parse
from aster.engine.voice import DEFAULT_MODEL, PiperSynth, VoiceConfig, VoiceUnavailable


def test_empty_text_returns_none(tmp_path):
    synth = PiperSynth(VoiceConfig(model_path=tmp_path / "missing.onnx", speaker_id=None))
    assert synth.synthesize(parse("   ")) is None


def test_unavailable_voice_raises(tmp_path, monkeypatch):
    import aster.engine.voice as voice

    monkeypatch.setattr(voice, "FALLBACK_MODEL", tmp_path / "also-missing.onnx")
    monkeypatch.setattr(voice, "DEFAULT_MODEL", tmp_path / "missing.onnx")
    monkeypatch.setenv("ASTER_VOICE_DIR", str(tmp_path))
    synth = PiperSynth(VoiceConfig(model_path=tmp_path / "missing.onnx"))
    with pytest.raises(VoiceUnavailable):
        synth.speak("hi")


@pytest.mark.skipif(not DEFAULT_MODEL.exists(), reason="voice model not installed")
def test_real_synthesis_returns_wav_bytes():
    synth = PiperSynth()
    data = synth.speak("[casual] hey. rough day?")
    assert data is not None
    assert data[:4] == b"RIFF"
    assert len(data) > 4000
