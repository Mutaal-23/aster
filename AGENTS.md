# AGENTS.md — working rules for Aster

## What this is

A private companion runtime. One owner. Local-first. Two targets: Linux and
Windows desktop.

## Hard rules

- Only the intelligence API may be paid. No paid TTS, STT, storage, vector
  service, hosting or GPU.
- The runtime stays small. It coordinates; it does not become a second agent
  framework.
- Secrets never enter a prompt, a log, or a commit.
- No dependency without a line in `docs/decisions.md` saying why.
- No capability without a gate: a written check for latency, accuracy or task
  success, measured on this machine. Numbers are recorded, never promised.
- Nothing self-applies. Proposals are diffs; the owner approves.

## Engineering

- Python 3.12. `ruff` + `pytest` green before any merge.
- Every external service (model lane, TTS, ASR, OCR, tools) has a fake for
  tests. UI never blocks; inference never runs on the Qt thread.
- Small diffs. Read before editing. Match surrounding style.
- No `shell=True`. Exact-argv allowlists. Approval gate before any mutation.

## Scope discipline

- One task per session. If a session passes ~15 exchanges, stop and recommend a
  fresh one.
- Keep replies short. No recaps, no restating the request, no summaries of what
  was just done.
- Never echo file contents back; show only the changed lines.
- Delegate exploration when it means reading many files.

## Decisions

Numbered, dated, with the reason and the alternative. Superseded decisions are
struck through, never deleted. `docs/decisions.md` is authoritative; chat is
not.

## Daily checkpoint

Before work each day: `journal/YYYY-MM-DD.md` with goal, gates to test, risks,
and decisions needed from the owner. Commit and push it first, then build.
