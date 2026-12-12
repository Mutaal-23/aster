"""Piper speech synthesis, local and free (D-012).

Loads a voice once, synthesises to WAV bytes, applies register pacing. The
renderer stays swappable: anything that returns WAV bytes works.
"""

from __future__ import annotations

import io
import os
import threading
import wave
from dataclasses import dataclass
from pathlib import Path

from .text_tags import ParsedText, parse

DEFAULT_MODEL = Path.home() / ".cache" / "aster-bench" / "tts" / "en_US-libritts_r-medium.onnx"
FALLBACK_MODEL = Path.home() / ".cache" / "aster-bench" / "tts" / "en_GB-alba-medium.onnx"
DEFAULT_SPEAKER = 120
DEFAULT_SCALE = 1.68


class VoiceUnavailable(RuntimeError):
    pass


@dataclass
class VoiceConfig:
    model_path: Path = DEFAULT_MODEL
    speaker_id: int | None = DEFAULT_SPEAKER
    length_scale: float = DEFAULT_SCALE


class PiperSynth:
    """Thread-safe: PiperVoice is not, so calls are serialised."""

    def __init__(self, config: VoiceConfig | None = None) -> None:
        self.config = config or VoiceConfig()
        self._voice = None
        self._lock = threading.Lock()

    def _candidates(self) -> list[Path]:
        dirs: list[Path] = []
        env_dir = os.environ.get("ASTER_VOICE_DIR")
        if env_dir:
            dirs.append(Path(env_dir))
        dirs.extend([self.config.model_path.parent, DEFAULT_MODEL.parent])
        names = [self.config.model_path.name, DEFAULT_MODEL.name, FALLBACK_MODEL.name]
        seen: list[Path] = []
        for d in dirs:
            for n in names:
                p = d / n
                if p not in seen:
                    seen.append(p)
        return seen

    def _load(self):
        if self._voice is not None:
            return self._voice
        path = next((p for p in self._candidates() if p.exists()), self.config.model_path)
        if not path.exists():
            raise VoiceUnavailable(f"no voice model at {path}")
        try:
            from piper import PiperVoice
        except ImportError as exc:  # pragma: no cover - env dependent
            raise VoiceUnavailable("piper-tts not installed") from exc
        self._voice = PiperVoice.load(str(path))
        return self._voice

    def synthesize(self, parsed: ParsedText) -> bytes | None:
        """Return WAV bytes, or None when there is nothing to say."""
        if not parsed.text:
            return None
        with self._lock:
            voice = self._load()
            try:
                from piper import SynthesisConfig
            except ImportError:  # pragma: no cover
                SynthesisConfig = None
            buffer = io.BytesIO()
            with wave.open(buffer, "wb") as wav:
                if SynthesisConfig is not None:
                    cfg = SynthesisConfig(
                        speaker_id=self.config.speaker_id,
                        length_scale=self.config.length_scale * parsed.length_scale,
                        normalize_audio=True,
                    )
                    voice.synthesize_wav(parsed.text, wav, syn_config=cfg)
                else:  # pragma: no cover
                    voice.synthesize_wav(parsed.text, wav)
            return buffer.getvalue()

    def speak(self, text: str) -> bytes | None:
        return self.synthesize(parse(text))
