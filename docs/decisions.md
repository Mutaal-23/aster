# Decisions

Numbered, dated, with the reason and the alternative considered. Superseded
entries stay, struck through.

---

## Scope

**D-001 — One owner, local-first, two desktop targets.**
Single-user companion on the owner's machine. Linux and Windows desktop. No
cloud service, no multi-user, no web deployment. Alternative rejected: hosted
backend (cost rule, privacy rule, and the previous project's always-on VM made
every tool turn depend on a machine without a desktop).

**D-002 — The runtime is the person; the model is the mouth.**
Identity, mood, memory, opinions and goals live in local state. The model
renders a reply from that state. Alternative rejected: putting persona entirely
in a system prompt — that is a stateless script and produces assistant-speak.

**D-003 — Accuracy, then speed, then fluency.**
Every gate is judged in that order. A fast wrong answer is a defect.

---

## Technical

**D-004 — Python 3.12 + PySide6, one process.**
Qt on the main thread, asyncio engine alongside, inference in worker threads.
No HTTP between UI and engine; no localhost. Alternative rejected: Electron/Tauri
webview (heavier, no native audio/desktop APIs), and separate engine service
(memory and startup cost for no benefit at this size).

**D-005 — Portable tree, offline bootstrap (supersedes Nuitka).**
`scripts/package.sh` stages `src/`, `persona/`, runtime wheels and voice models
into one directory and archives it (`tar.zst`). `bootstrap.sh` creates the venv
offline from the bundled wheels; `run.sh` starts the app. No root, no network on
first run. Measured: 290 MB archive, bootstraps and imports cleanly on a clean
directory, Piper synthesises from `./voices`. Nuitka was dropped as unproven and
slow to iterate; the portable tree is testable today. Windows: same script with
`.zip` output, unverified.

**D-006 — SQLite + FTS5, local embeddings.**
WAL mode, versioned migrations. Recall = FTS5 + local `fastembed` vectors fused
with RRF. No hosted vector store; no remote embedding call.

**D-007 — Only the intelligence API may cost money.**
Voice, vision, OCR, memory, embeddings, scheduling and packaging stay local and
free. A daily quota guard degrades to free/local lanes when the cap is reached.

**D-008 — Approval gate for anything that mutates.**
Reads are free. Mutations, spending, network writes and system changes need
explicit approval. No sudo, ever. Downloads allowed in user space only.
Alternative rejected: blanket auto-approve (`--auto`) — unattended mutation is
how a companion becomes a liability.

---

## Measured gates (2026-12-11/12, i7-1185G7, 4C/8T, 15 GB RAM, no GPU)

**D-009 — Eyes: tesseract for text, Mirage for understanding.**
tesseract reads a 1280x720 crop in ~1.0 s and a 4K screen in ~1.7 s. Mirage
(Cactus, 21.6 MB, CPU) returns scene + objects + text in 1.2-1.9 s, but collapses
on a full 4K desktop (3 junk strings) because it downsizes internally. Kept both:
tesseract = text path, Mirage = crops, camera frames, form extraction.

**D-010 — Ears: Whistle, local.**
Cactus Whistle, 16.9 MB, near-perfect on a 10 s LibriSpeech clip (one word
wrong), 4x realtime, ~2.1 s TTFT batch. No paid STT, no audio leaving the
machine.

**D-011 — Reflex layer: Needle 3, local, confidence-gated.**
Cactus Needle 3, 33.7 MB, ~450 ms, 79 MB RAM. It is a grounded tool-call
extractor, not a chat model: explicit commands resolve at 0.58-0.64 confidence,
vague queries do not. Used only when confidence >= ~0.5 and the extracted call
validates; otherwise the model decides.

**D-012 — TTS: Piper, owner-selected.**
Kokoro rejected: int8 output is noisy when normalised and runs at ~1.0x
realtime on this CPU. Piper runs 14-25x realtime. Owner chose, by ear:
`en_US-libritts_r-medium` speaker 120 (`length_scale` 1.68) primary, speaker 60
(1.56) alternate, `en_GB-alba-medium` (1.32) fallback. 904 speakers in one 79 MB
file, so voice variety per scene costs no download. Runtime is `piper-tts`
(Python); the old Piper binary crashes on current phoneme maps.

**D-013 — Lanes: free model speaks, DeepSeek thinks.**
Measured on 10 persona prompts with an identical card:
- voice/surface chat: `opencode-go/subq-savant-1.4-free` (free, warmer, sharper
  callbacks; beta — may change).
- brain: reason, tools, execution: `opencode-go/deepseek-v4.1-flash` at low
  effort.
- fallback for both: `deepseek-v4.1-flash`.
Muse Ember 1.1 Free is region-blocked here. Models served only by providers that
train on request data (`beam-contributor`, `iceman-contributor-free`) are refused
by the account's privacy setting. Single 10-prompt sample for tone; latency
measured separately on four candidates: glm-5.3-flash 1.5 s, minimax-m3.1-flash
2.1 s, mimo-v2.6-flash 2.8 s, qwen3.8-flash 3.2 s.

---

## Architecture

**D-014 — The surface decides whether the deep brain is needed.**
The cheap lane answers and reports `mode: say | think | say+think`. Only `think`
invokes the reasoning lane. Quota protection is structural, not prompt text.

**D-015 — Four deep-instruction variants.**
`normal`, `normal_blurt` (surface already spoke), `interrupt` (user cut in), and
continuation. One short instruction line, placed last, nearest the generation
point, so it outweighs the persona above it.

**D-016 — Speculative turns and `protect`.**
Every utterance opens a turn immediately. A newer utterance prunes unprotected
turns and cancels their generation. `protect` fires when speech starts.
`my_partial` carries the words she was mid-saying when interrupted.

**D-017 — Emotion registers and SFX tags.**
Spoken lines carry `[register_emotion]`; registers are polite, casual, serious,
intimate, whisper. Inline `【Sfx】` tags become audio. Parsed locally before TTS.
Includes a pronunciation map. This is the main lever on "sounds alive" that
costs nothing.

**D-018 — Daily scenes.**
2-4 stages per time slot; one chosen per day; injected as the current situation.
Gives the same persona a different texture morning vs late night.

**D-019 — Composite turn pipeline.**
`reflex → state → voice → editor → speak → remember`. One paid model call per
turn. The editor (deterministic) removes assistant-speak, enforces dynamic
length, repairs tags and suppresses apologies before anything is spoken.

**D-020 — Self-knowledge is generated, never guessed.**
`capabilities.json` (live registry, lanes, sensors, quota), `body.json` (avatar,
expressions, wardrobe), `self.md` (identity, opinions, goals), `codebase.md`
(repo map generated by script), `history.md` (dated change log). Injected each
turn. Prevents both "I can't do that" and invented abilities.

**D-021 — Improvement loop with gates.**
observe → detect → propose → test on the golden set → owner approves → record →
auto-revert on regression. Alone only inside the sandbox. Never: disable the
approval gate, delete memory, exceed the cap, self-apply to main.

**D-022 — Senses are event-driven, never always-on.**
Hearing, sight, touch, time, interoception and environment, each with a trigger
and a rate limit. Camera and network are approval-gated. Continuous perception
costs battery and privacy for almost no value.

**D-023 — Attention is a limited workspace.**
5-10 salient items per turn: last utterance, one or two recalls, mood, active
goal, maybe a screen detail. The limitation is the mechanism.

**D-024 — Sentience boundary.**
She may say she persists, remembers, has moods and preferences, and cares about
outcomes. She does not claim to experience. Written into `self.md`; answered the
same way every time.

**D-025 — Naming.**
Project **Aster**, agent **Maren**. Private repo `Mutaal-23/aster`. Old
XeRa-2.0 is archived, not deleted.

**D-026 — OpenCode Go endpoint and model ids (measured 2026-12-12).**
Base URL `https://opencode.ai/zen/go/v1`, OpenAI-compatible
`/chat/completions`. Three facts found by testing, not docs:
- Model ids must be **bare** (`deepseek-v4.1-flash`, `subq-savant-1.4-free`);
  the `opencode-go/` prefix is rejected as "not included in OpenCode Go".
- Cloudflare rejects the default urllib User-Agent with HTTP 403 (code 1010);
  a real UA is required.
- The API requires an `x-opencode-session` header or returns
  `MissingSessionID`.
Measured cost per trivial call: `subq-savant-1.4-free` reports
`list_cost: 0` and `allowance: 0` (billed as free); `deepseek-v4.1-flash`
reports an allowance charge (~2.5e-05 for 100 tokens) and spends
reasoning tokens even at low effort. Credentials live in
`~/.config/aster/env` (mode 600, never committed).

**D-027 — Length is intent-driven, not fixed.**
A turn's word budget comes from the request, not a constant: ~25 when willingness
is low, ~70 for chat, ~260 when the owner asks for ideas, an explanation or a
plan. The prompt states the same rule so the model does not pad or truncate.
Measured after the change: "hey" → 5 words, "got any ideas for a rag demo
project" → 226 words, both without clamping artefacts.

**D-028 — Cost-aware routing, measured per turn.**
`subq-savant-1.4-free` is free and fast (~2 s) **only when not streamed**: its SSE
carries reasoning but no content, which produced empty replies. So the free lane
never streams. Measured cost of a paid long turn with the full persona block:
~$0.00036; short free turns cost $0.00. Routing:
- every chat turn (`say`), any length: the free lane, non-stream (~2 s short,
  ~6-10 s for a long answer). Free is the default even when it is slower; the
  free model is expected to be swapped when a better free one appears.
- reasoning / planning (`think`): `deepseek-v4.1-flash`
- if the free lane errors: one paid retry (`glm-5.3-flash`) so the turn still lands
Every turn writes a `usage` row (real `list_cost` when reported, character-based
estimate for streamed turns). `ASTER_DAILY_CAP_USD` (default 0.10) forces the
free lane once the day's spend is reached.
