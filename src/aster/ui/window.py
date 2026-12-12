"""Main window: avatar left, chat right. Warm palette, no chrome (D-004)."""

from __future__ import annotations

import os
import threading
import time
from html import escape

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLineEdit,
    QPushButton,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from ..engine.audio import play_wav
from ..engine.text_tags import parse
from ..engine.voice import PiperSynth
from .avatar import Avatar
from .worker import Bridge, TurnWorker

INITIATIVE_SECONDS = int(os.environ.get("ASTER_INITIATIVE_SECONDS", "0"))


class Window(QWidget):
    def __init__(self, engine) -> None:
        super().__init__()
        self.engine = engine
        self.synth = PiperSynth()
        self.bridge = Bridge(engine.bus)
        self.worker: TurnWorker | None = None
        self.last_activity = time.time()
        self.last_initiative = 0.0
        self._stream_open = False

        self.setWindowTitle("Aster")
        self.resize(980, 620)
        self.setStyleSheet(
            """
            QWidget { background: #17151a; color: #e6ddd0; font-size: 14px; }
            QTextBrowser { background: #1d1a20; border: 1px solid #2c2730;
                           border-radius: 10px; padding: 10px; }
            QLineEdit { background: #221e26; border: 1px solid #332c3a;
                        border-radius: 12px; padding: 10px; }
            QLineEdit:disabled { color: #6b6270; }
            QPushButton { background: #332c3a; border: none; border-radius: 12px;
                          padding: 10px 16px; }
            QPushButton:hover { background: #3f3648; }
            QPushButton:disabled { color: #6b6270; }
            """
        )

        self.avatar = Avatar()
        self.chat = QTextBrowser()
        self.chat.setOpenExternalLinks(False)
        self.input = QLineEdit()
        self.input.setPlaceholderText("say something…")
        self.send = QPushButton("Send")

        right = QVBoxLayout()
        right.setSpacing(10)
        right.addWidget(self.chat, stretch=1)
        row = QHBoxLayout()
        row.addWidget(self.input, stretch=1)
        row.addWidget(self.send)
        right.addLayout(row)

        root = QHBoxLayout(self)
        root.setContentsMargins(16, 16, 16, 16)
        root.setSpacing(16)
        root.addWidget(self.avatar, stretch=0)
        root.addLayout(right, stretch=1)

        self.send.clicked.connect(self._on_send)
        self.input.returnPressed.connect(self._on_send)
        self.input.setFocus(Qt.OtherFocusReason)

        self.bridge.started.connect(self._on_started)
        self.bridge.token.connect(self._on_token)
        self.bridge.ended.connect(self._on_ended)

        self.timer = QTimer(self)
        self.timer.setInterval(60_000)
        self.timer.timeout.connect(self._maybe_initiate)
        if INITIATIVE_SECONDS > 0:
            self.timer.start()

    # chat helpers ---------------------------------------------------------
    def _append(self, name: str, text: str, who: str = "maren") -> None:
        colour = "#c9a227" if who == "maren" else "#8ab4f8"
        self.chat.append(
            f'<p style="color:{colour};margin:0 0 2px 0"><b>{name}</b></p>'
            f'<p style="margin:0 0 12px 0">{text}</p>'
        )

    # turn -----------------------------------------------------------------
    def _on_send(self) -> None:
        if self.worker is not None:
            return
        text = self.input.text().strip()
        if not text:
            return
        self.input.clear()
        self.last_activity = time.time()
        self._append("You", escape(text), who="you")
        self._start_turn(text)

    def _start_turn(self, text: str) -> None:
        self.worker = TurnWorker(self.engine, text, self)
        self.worker.failed.connect(self._on_failed)
        self.worker.finished.connect(self._on_worker_done)
        self.send.setEnabled(False)
        self.avatar.set_state("thinking")
        self.worker.start()

    def _on_started(self, _text: str) -> None:
        self.avatar.set_state("thinking")

    def _on_token(self, delta: str) -> None:
        if not self._stream_open:
            self.chat.append('<p style="color:#c9a227;margin:0 0 2px 0"><b>Maren</b></p>')
            self.chat.append("<p></p>")
            self._stream_open = True
        self.avatar.set_state("speaking")
        self.chat.moveCursor(self.chat.textCursor().MoveOperation.End)
        self.chat.insertPlainText(delta)

    def _on_ended(self, text: str, model: str) -> None:
        if self._stream_open:
            self.chat.append("")  # close the streamed paragraph
            self._stream_open = False
        else:
            self._append("Maren", escape(text))
        self.avatar.set_mood(self.engine.state.mood.valence)
        self.avatar.set_state("idle")
        self._speak(text)

    def _on_failed(self, message: str) -> None:
        self._append("Maren", f"…something broke: {escape(message)}")
        self.avatar.set_state("idle")

    def _on_worker_done(self) -> None:
        self.worker = None
        self.send.setEnabled(True)
        self.input.setFocus(Qt.OtherFocusReason)

    # voice ----------------------------------------------------------------
    def _speak(self, text: str) -> None:
        def _run() -> None:
            try:
                data = self.synth.synthesize(parse(text))
                play_wav(data)
            except Exception:  # voice is optional; never break the chat
                pass

        threading.Thread(target=_run, daemon=True).start()

    # initiative -----------------------------------------------------------
    def _maybe_initiate(self) -> None:
        if self.worker is not None:
            return
        if time.time() - self.last_activity < INITIATIVE_SECONDS:
            return
        if time.time() - self.last_initiative < 3600:
            return
        self.last_initiative = time.time()
        threading.Thread(target=self.engine.initiate, daemon=True).start()
