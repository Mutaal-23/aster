"""Main window: avatar left, chat right. Warm palette, no chrome (D-004)."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLineEdit,
    QPushButton,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from .avatar import Avatar


class Window(QWidget):
    def __init__(self, engine) -> None:
        super().__init__()
        self.engine = engine
        self.setWindowTitle("Aster")
        self.resize(980, 620)
        self.setStyleSheet(
            """
            QWidget { background: #17151a; color: #e6ddd0; font-size: 14px; }
            QTextBrowser { background: #1d1a20; border: 1px solid #2c2730;
                           border-radius: 10px; padding: 10px; }
            QLineEdit { background: #221e26; border: 1px solid #332c3a;
                        border-radius: 12px; padding: 10px; }
            QPushButton { background: #332c3a; border: none; border-radius: 12px;
                          padding: 10px 16px; }
            QPushButton:hover { background: #3f3648; }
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
        self._append("Maren", "…up. Give me a second.", who="maren")

    def _append(self, name: str, text: str, who: str = "maren") -> None:
        colour = "#c9a227" if who == "maren" else "#8ab4f8"
        self.chat.append(f'<p style="color:{colour};margin:0 0 2px 0"><b>{name}</b></p>'
                         f'<p style="margin:0 0 12px 0">{text}</p>')

    def _on_send(self) -> None:
        text = self.input.text().strip()
        if not text:
            return
        self.input.clear()
        self._append("You", text, who="you")
        self.avatar.set_state("thinking")
        reply = self.engine.respond(text)
        self._append("Maren", reply or "…")
        self.avatar.set_mood(self.engine.state.mood.valence)
        self.avatar.set_state("idle")
