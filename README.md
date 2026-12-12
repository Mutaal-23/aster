# Aster

A private, local-first companion that lives on your machine. The agent is
**Maren**.

Not a chatbot wrapper. A small runtime that keeps a persistent self — mood,
memory, opinions, goals — and uses an API model only as the mouth.

## Status

Prototype in progress. First gate: **2026-12-18**. Ship: **2026-12-23**.

Every capability enters through a measured gate. If it fails, it ships as a
flagged stub or not at all.

## Principles

1. Only the intelligence API may cost money. Voice, vision, memory, UI and
   packaging are local and free.
2. Nothing leaves the machine except what is deliberately sent to the model.
3. Accuracy first, then speed, then fluency. Never trade a correct result for
   a fast one.
4. The runtime is the person; the model is the mouth.
5. Every choice is a decision record with a reason. Nothing is decided by vibe.

## Constraints

- Targets Linux and Windows desktops. No browser tab, no visible local server.
- Must run on a 4-core laptop with no GPU: ~1 GB of local models, not 40.
- The owner approves anything that changes state, spends money or touches
  system configuration. No sudo, ever.

## Layout (planned)

```
src/aster/       engine: state, memory, lanes, reflex, voice, tools
src/aster/ui/    PySide6 shell
persona/         voice card, anchors, self.md
docs/            decisions, design, gates
journal/         dated checkpoints
tests/
```

## Read first

- `AGENTS.md` — engineering rules
- `docs/decisions.md` — every locked choice and why
- `docs/design.md` — runtime architecture
- `persona/voice-card.md` — who Maren is (owner-authored)

## Dev

```bash
uv venv --python 3.12 .venv
# install deps from the local wheel cache (see scripts/install_deps.sh)
scripts/run.sh                     # opens the window
.venv/bin/python -m pytest -q      # 59 tests
PYTHONPATH=src .venv/bin/python scripts/check_lane.py   # verifies the API lane
```

Credentials live in `~/.config/aster/env` (mode 600, never committed):

```
OPENCODE_GO_BASE_URL=https://opencode.ai/zen/go/v1
OPENCODE_GO_API_KEY=...
```

Without a key the app runs on a fake lane, so nothing can spend money by accident.

Environment knobs:

| Variable | Meaning |
| --- | --- |
| `ASTER_VOICE_MODEL` | model for chat/voice turns (default `subq-savant-1.4-free`) |
| `ASTER_BRAIN_MODEL` | model for reasoning turns (default `deepseek-v4.1-flash`) |
| `ASTER_INITIATIVE_SECONDS` | idle seconds before she may speak first; `0` disables |

Data lives in `~/.local/share/aster/aster.db`.
