"""Application entry: Qt shell + engine."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import QApplication

from .engine.lanes import lane_from_env
from .engine.loop import Engine
from .engine.store import Store
from .engine.tools import build_gate
from .ui.window import Window

PERSONA = Path(__file__).resolve().parents[2] / "persona"


def data_dir() -> Path:
    base = Path.home() / ".local" / "share" / "aster"
    base.mkdir(parents=True, exist_ok=True)
    return base


def load_persona_block() -> str:
    card = PERSONA / "voice-card.md"
    return card.read_text(encoding="utf-8") if card.exists() else ""


def build_engine() -> Engine:
    store = Store(data_dir() / "aster.db")
    return Engine(
        store=store,
        lane=lane_from_env(),
        persona_block=load_persona_block(),
        gate=build_gate(store),
    )


def main() -> int:
    app = QApplication.instance() or QApplication([])
    engine = build_engine()
    window = Window(engine)
    window.show()
    return app.exec()
