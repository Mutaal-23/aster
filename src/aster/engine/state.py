"""Affect and willingness. The self lives here, outside the model (D-002, D-019).

Mood moves slowly, is appraised from what happens, and decays toward baseline.
Willingness gates how much she says and how warm it is.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass

BASELINE = {"valence": 0.15, "arousal": 0.30, "energy": 0.70, "willingness": 0.85}
BOUNDS = (-1.0, 1.0)


def _clamp(value: float, low: float = BOUNDS[0], high: float = BOUNDS[1]) -> float:
    return max(low, min(high, value))


@dataclass
class Mood:
    valence: float = BASELINE["valence"]
    arousal: float = BASELINE["arousal"]
    energy: float = BASELINE["energy"]
    willingness: float = BASELINE["willingness"]

    def as_dict(self) -> dict[str, float]:
        return {k: round(v, 3) for k, v in asdict(self).items()}

    def describe(self) -> str:
        """Compact text for the prompt — numbers, not prose (D-023)."""
        v, a, e, w = self.valence, self.arousal, self.energy, self.willingness
        tone = "warm" if v > 0.25 else "cool" if v < -0.15 else "even"
        pace = "quick" if a > 0.55 else "slow" if a < 0.2 else "steady"
        return f"tone={tone} pace={pace} energy={e:.2f} willingness={w:.2f}"


class StateEngine:
    """Appraisal -> mood -> willingness. Persisted by the store."""

    def __init__(self, mood: Mood | None = None) -> None:
        self.mood = mood or Mood()

    def appraise(
        self,
        *,
        down: bool = False,
        stalled: bool = False,
        praise: bool = False,
        conflict: bool = False,
        effort: float = 0.0,
    ) -> Mood:
        m = self.mood
        if down:
            m.valence -= 0.12
            m.energy -= 0.10
            m.arousal -= 0.05
        if stalled:
            m.arousal += 0.10
            m.willingness -= 0.12
        if praise:
            m.valence += 0.08
            m.willingness += 0.05
        if conflict:
            m.valence -= 0.10
            m.arousal += 0.15
            m.willingness -= 0.10
        if effort:
            m.energy -= 0.05 * effort
            m.arousal += 0.03 * effort
        m.valence = _clamp(m.valence)
        m.arousal = _clamp(m.arousal, 0.0, 1.0)
        m.energy = _clamp(m.energy, 0.0, 1.0)
        m.willingness = _clamp(m.willingness, 0.05, 1.0)
        return m

    def decay(self, minutes: float) -> Mood:
        """Drift back toward baseline. Half-life ~ 90 minutes."""
        factor = 0.5 ** (minutes / 90.0)
        m = self.mood
        for key, base in BASELINE.items():
            current = getattr(m, key)
            setattr(m, key, _clamp(current + (base - current) * (1 - factor),
                                   0.0 if key != "valence" else -1.0, 1.0))
        return m

    def length_budget(self) -> int:
        """Soft cap on words for the reply. Low willingness -> short."""
        m = self.mood
        if m.willingness < 0.35:
            return 25
        if m.willingness < 0.6:
            return 60
        return 120
