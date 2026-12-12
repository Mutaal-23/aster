"""Bridge engine events to Qt signals, and run turns off the UI thread."""

from __future__ import annotations

from PySide6.QtCore import QObject, QThread, Signal


class Bridge(QObject):
    token = Signal(str)
    started = Signal(str)
    ended = Signal(str, str)  # text, model
    status = Signal(str)
    approval = Signal(str, str)  # tool, approval_id

    def __init__(self, bus) -> None:
        super().__init__()
        bus.subscribe("turn.token", self._token)
        bus.subscribe("turn.started", self._started)
        bus.subscribe("turn.ended", self._ended)
        bus.subscribe("turn.status", self._status)
        bus.subscribe("approval.requested", self._approval)

    def _token(self, event) -> None:
        self.token.emit(str(event.data.get("text", "")))

    def _started(self, event) -> None:
        self.started.emit(str(event.data.get("text", "")))

    def _ended(self, event) -> None:
        self.ended.emit(str(event.data.get("text", "")), str(event.data.get("model", "")))

    def _status(self, event) -> None:
        self.status.emit(str(event.data.get("stage", "")))

    def _approval(self, event) -> None:
        self.approval.emit(
            str(event.data.get("tool", "")), str(event.data.get("approval_id", ""))
        )


class TurnWorker(QThread):
    failed = Signal(str)

    def __init__(self, engine, text: str, parent=None) -> None:
        super().__init__(parent)
        self.engine = engine
        self.text = text

    def run(self) -> None:  # pragma: no cover - needs a Qt event loop
        try:
            self.engine.turn(self.text)
        except Exception as exc:  # never kill the UI over one turn
            self.failed.emit(str(exc))
