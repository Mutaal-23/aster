"""Placeholder avatar: a small animated face (D-004, brief).

Draws only with Qt primitives so it ships with zero assets. The interface is the
same shape a VRM renderer will use later: set_state(), set_mood().
"""

from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QWidget

STATES = ("idle", "thinking", "speaking", "listening")


class Avatar(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMinimumSize(260, 320)
        self._state = "idle"
        self._mood = 0.15
        self._t = 0.0
        self._blink = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(33)
        self._timer.timeout.connect(self._tick)
        self._timer.start()

    def set_state(self, state: str) -> None:
        self._state = state if state in STATES else "idle"
        self.update()

    def set_mood(self, valence: float) -> None:
        self._mood = max(-1.0, min(1.0, valence))
        self.update()

    def _tick(self) -> None:
        self._t += 0.033
        # blink every ~4s for 120ms
        phase = self._t % 4.0
        self._blink = 1.0 if phase > 3.88 else 0.0
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802 (Qt API)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        p.fillRect(self.rect(), QColor("#17151a"))

        cx, cy = w / 2, h * 0.46
        breath = math.sin(self._t * 1.6) * 2.5
        r = min(w, h) * 0.30

        # head
        p.setPen(QPen(QColor("#3a3440"), 2))
        p.setBrush(QColor("#e8d9c5"))
        p.drawEllipse(QPointF(cx, cy + breath), r * 0.82, r)

        # hair cap
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#4a3b35"))
        p.drawChord(
            QRectF(cx - r * 0.82, cy + breath - r, r * 1.64, r * 1.5),
            0,
            180 * 16,
        )

        # eyes
        eye_y = cy + breath - r * 0.12
        eye_dx = r * 0.32
        open_scale = 1.0 - 0.9 * self._blink
        look = {"thinking": -2, "listening": 1}.get(self._state, 0)
        for sign in (-1, 1):
            ex = cx + sign * eye_dx + look
            p.setBrush(QColor("#2b2229"))
            p.drawEllipse(QPointF(ex, eye_y), r * 0.07, r * 0.09 * open_scale)

        # mouth: a small curve that reacts to state and mood
        mouth_w = r * 0.26
        curve = -4 if self._mood > 0 else 3
        if self._state == "speaking":
            mouth_w = r * 0.30
        pen = QPen(QColor("#7a4b45"), 2)
        p.setPen(pen)
        rect = QRectF(cx - mouth_w, cy + breath + r * 0.30, mouth_w * 2, r * 0.16)
        p.setBrush(Qt.NoBrush)
        p.drawArc(rect, 200 * 16, (180 - curve * 4) * 16)

        # state ring
        ring = {
            "thinking": QColor("#c9a227"),
            "speaking": QColor("#7fb069"),
            "listening": QColor("#6d9dc5"),
            "idle": QColor("#2f2a33"),
        }[self._state]
        p.setPen(QPen(ring, 2))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(QPointF(cx, cy + breath), r * 1.15, r * 1.3)
