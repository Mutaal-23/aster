"""Audio playback without Qt Multimedia (not in PySide6-Essentials).

Pipe WAV bytes to a system player in a short-lived thread. Never blocks the UI.
"""

from __future__ import annotations

import shutil
import subprocess
import tempfile
import threading
from pathlib import Path

PLAYERS = (("pw-play", ["pw-play"]), ("aplay", ["aplay", "-q"]), ("paplay", ["paplay"]))
_cache = Path.home() / ".cache" / "aster" / "tts"


def _player() -> list[str] | None:
    for name, argv in PLAYERS:
        if shutil.which(name):
            return argv
    return None


def available() -> bool:
    return _player() is not None


def play_wav(data: bytes | None) -> threading.Thread | None:
    """Play WAV bytes. Returns the thread, or None if nothing can play."""
    if not data:
        return None
    argv = _player()
    if argv is None:
        return None
    _cache.mkdir(parents=True, exist_ok=True)

    def _run() -> None:
        with tempfile.NamedTemporaryFile(dir=_cache, suffix=".wav", delete=False) as handle:
            handle.write(data)
            path = handle.name
        try:
            subprocess.run([*argv, path], check=False, timeout=120)
        finally:
            Path(path).unlink(missing_ok=True)

    thread = threading.Thread(target=_run, daemon=True)
    thread.start()
    return thread
