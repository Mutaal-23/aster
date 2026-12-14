"""Audio playback without Qt Multimedia (not in PySide6-Essentials).

Pipe WAV bytes to a system player in a short-lived thread. Never blocks the UI.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

PLAYERS = (("pw-play", ["pw-play"]), ("aplay", ["aplay", "-q"]), ("paplay", ["paplay"]))
_cache = Path.home() / ".cache" / "aster" / "tts"


def _player() -> list[str] | None:
    if sys.platform == "win32":
        return []  # winsound plays the file directly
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
            if sys.platform == "win32":
                import winsound

                winsound.PlaySound(path, winsound.SND_FILENAME | winsound.SND_NODEFAULT)
            else:
                subprocess.run([*argv, path], check=False, timeout=120)
        finally:
            Path(path).unlink(missing_ok=True)

    thread = threading.Thread(target=_run, daemon=True)
    thread.start()
    return thread


class Speaker:
    """Streaming speech: clauses are queued as they arrive, spoken in order.

    One worker thread, so synthesis never blocks the UI or the next token.
    """

    def __init__(self, synth, player=play_wav, min_chars: int = 18) -> None:
        import queue

        self.synth = synth
        self.player = player
        self.min_chars = min_chars
        self.queue: "queue.Queue[str | None]" = queue.Queue()
        self.buffer = ""
        self.thread = threading.Thread(target=self._loop, daemon=True)
        self.thread.start()

    # producer ------------------------------------------------------------
    def feed(self, delta: str) -> None:
        self.buffer += delta
        text = self.buffer
        cut = max(text.rfind("."), text.rfind("!"), text.rfind("?"), text.rfind("…"))
        if cut >= self.min_chars - 1:
            clause, self.buffer = text[: cut + 1].strip(), text[cut + 1 :]
            if clause:
                self.queue.put(clause)

    def flush(self) -> None:
        rest = self.buffer.strip()
        self.buffer = ""
        if rest:
            self.queue.put(rest)

    def close(self) -> None:
        self.flush()
        self.queue.put(None)

    def wait(self, timeout: float = 30.0) -> None:
        self.thread.join(timeout)

    # consumer ------------------------------------------------------------
    def _loop(self) -> None:
        from .text_tags import parse

        while True:
            clause = self.queue.get()
            if clause is None:
                return
            try:
                data = self.synth.synthesize(parse(clause))
                self.player(data)
            except Exception:  # voice is best-effort, never fatal
                continue
