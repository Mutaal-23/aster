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

from ..engine.audio import Speaker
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
        self.pending_approval: str | None = None
        self.speaker: Speaker | None = None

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
        self.approve_btn = QPushButton("Approve")
        self.approve_btn.hide()
        self.deny_btn = QPushButton("Deny")
        self.deny_btn.hide()

        right = QVBoxLayout()
        right.setSpacing(10)
        right.addWidget(self.chat, stretch=1)
        row = QHBoxLayout()
        row.addWidget(self.input, stretch=1)
        row.addWidget(self.send)
        row.addWidget(self.approve_btn)
        row.addWidget(self.deny_btn)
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
        self.bridge.approval.connect(self._on_approval)
        self.approve_btn.clicked.connect(lambda: self._resolve_approval(True))
        self.deny_btn.clicked.connect(lambda: self._resolve_approval(False))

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
        self.speaker = Speaker(self.synth)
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
        if self.speaker is not None:
            self.speaker.feed(delta)

    def _on_ended(self, text: str, model: str) -> None:
        if self._stream_open:
            self.chat.append("")  # close the streamed paragraph
            self._stream_open = False
        else:
            self._append("Maren", escape(text))
        self.avatar.set_mood(self.engine.state.mood.valence)
        self.avatar.set_state("idle")
        if self.speaker is not None:
            if not self._stream_open:
                self.speaker.feed(text)
            self.speaker.close()
            self.speaker = None

    def _on_failed(self, message: str) -> None:
        self._append("Maren", f"…something broke: {escape(message)}")
        self.avatar.set_state("idle")

    def _on_worker_done(self) -> None:
        self.worker = None
        self.send.setEnabled(True)
        self.input.setFocus(Qt.OtherFocusReason)

    # approvals ------------------------------------------------------------
    def _on_approval(self, tool: str, approval_id: str) -> None:
        self.pending_approval = approval_id
        self._append("Maren", f"I need your okay for <b>{escape(tool)}</b>.", who="maren")
        self.approve_btn.setText(f"Approve {tool}")
        self.approve_btn.show()
        self.deny_btn.show()

    def _resolve_approval(self, approve: bool) -> None:
        approval_id = self.pending_approval
        self.pending_approval = None
        self.approve_btn.hide()
        self.deny_btn.hide()
        if not approval_id:
            return
        if approve:
            threading.Thread(target=self.engine.approve, args=(approval_id,), daemon=True).start()
        else:
            self.engine.deny(approval_id)
            self._append("Maren", "Dropped it.", who="maren")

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
