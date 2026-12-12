# Aster — consolidated design notes (draft, nothing committed)

Last updated 2026-12-12. Repo not created yet; user asked for no commits until
frameworks and products are finalized.

## Locked decisions

- **D-101 Surface decides deep.** Cheap lane emits `mode: say|think|say+think`.
  Only `think` calls the reasoning model.
- **D-102 Four deep-instruction variants** (normal, normal_blurt, interrupt,
  fourth) — one short line last, nearest the generation point.
- **D-103 Speculative turns + protect.** New utterance prunes unprotected turns,
  cancels their generation; `protect` at speech start; `my_partial` on interrupt.
- **D-104 Emotion registers + SFX tags** parsed locally before TTS.
- **D-105 Daily scenes** — 2-4 stages per time slot, one per day.
- **D-106 Composite runtime, not a bigger prompt.** The runtime is the person;
  the model is the mouth. Pipeline: reflex → state → voice → editor → speak →
  remember. One paid model call per turn.
- **D-107 Self-knowledge is generated, never guessed.** `capabilities.json`,
  `body.json`, `self.md`, `codebase.md`, `history.md`; regenerated from the live
  system and injected each turn.
- **D-108 Improvement loop with gates.** observe → detect → propose → test →
  approve → record → auto-revert on regression. Nothing self-applies to main.
- **D-109 Senses are event-driven, not always-on.** Hearing, sight, touch, time,
  interoception, environment. Camera/network approval-gated.
- **D-110 Attention is a limited workspace.** 5-10 salient items per turn; the
  limitation is the mechanism.
- **D-111 Sentience boundary.** She may say she persists, remembers, has moods
  and preferences; she does not claim to experience. Written into `self.md`.

## Measured gates (this machine: i7-1185G7, 4C/8T, 15 GB, no GPU)

- **Eyes:** tesseract for screen text (1.0-1.7 s at 1280x720..4K). Mirage
  (21.6 MB) for crops/scene at 1.2-1.9 s; fails on full 4K desktop (3 junk
  strings). Both kept, different roles.
- **Ears:** Whistle (16.9 MB) — 4x realtime, 2.1 s TTFT on 10 s audio, one word
  wrong in 20+. Adopt.
- **Router:** Needle 3 (33.7 MB, 79 MB RAM, ~450 ms) — grounded tool extractor,
  not a chat model. Use as free reflex layer with confidence gate.
- **TTS:** Piper, owner-selected by ear. Kokoro rejected (int8 noise, ~1x
  realtime). Primary `en_US-libritts_r-medium` s120 (scale 1.68), alt s60
  (1.56), fallback `en_GB-alba-medium` (1.32). libritts_r = 904 speakers in one
  79 MB file. Runtime is `piper-tts` Python (old binary crashes on new phonemes).
  Medium voices 14-25x realtime.
- **Voice brain:** DeepSeek V4.1 Flash low. No local model in this class has
  usable persona (assistant prior, weak intent modelling, long-prompt decay).
- **Image gen:** hosted free (Pollinations → AI Horde). Local diffusion not
  viable on this CPU.

## Composite runtime detail

```
input
 1 REFLEX  local Needle/heuristics ~150-450 ms, free: appraisal, mode, tool
 2 STATE   SQLite: mood, energy, willingness, relationship, goals, scene, ledger
 3 VOICE   DeepSeek low, 1 call: render with emotion tags from state+memory
 4 EDITOR  deterministic: ban assistant-speak, length, tags, strip lists
 5 SPEAK   Piper + prosody from tags
 6 REMEMBER async: event, ledger, nightly queue
```

Turn cost: ~2.1-3.5k input + 100-200 output ≈ $0.0002-0.0008; with prefix
caching ~$0.0002-0.0004. 100 turns/day ≈ $0.03-0.06/day.

Mechanisms that create a self: feel-before-speaking, willingness as a number,
consistency ledger, allowed contradictions, deliberate imperfection, she speaks
first, nightly self-review.

Free "heart" levers: mood inertia/decay, willingness, ledger, editor, typing
delays, silence, relationship timeline, inside-joke registry, rituals, callbacks.

## Self-knowledge artifacts

| File | Source | Refresh |
| --- | --- | --- |
| `capabilities.json` | live tool registry, lanes, sensors, quota | startup + change |
| `body.json` | avatar format, expressions, outfits, current state | on change |
| `self.md` | identity, values, preferences, goals | nightly |
| `codebase.md` | repo walker script, module → purpose | daily |
| `history.md` | dated change log | append |

Improvement ladder: alone in sandbox → propose with diff → approve → never
(disable gate, delete memory, pass cap, self-apply to main).

## D-113 Naming (locked 2026-12-12)

Project **Aster**, agent **Maren**. Private repo `Mutaal-23/aster`. Supersedes
the earlier Aster/Vela pairing. Old XeRa-2.0 repo is archived, not deleted.

## D-112 Model lanes (locked 2026-12-12)

Gate run: 10 persona prompts, identical card, two models.

- **Voice / surface chat:** `opencode-go/subq-savant-1.4-free` — free, warmer,
  uses name, invents specific callbacks, teasing before comfort. Beta: may
  change or vanish.
- **Brain (think / tools / execution):** `opencode-go/deepseek-v4.1-flash` low.
- **Fallback for both:** `deepseek-v4.1-flash` low.
- Muse Ember 1.1 Free unavailable in region.
- Caveat: single 10-prompt sample, judged qualitatively.

## Open / next

1. **Brain gate (main agenda):** DeepSeek low vs free subscription models on the
   same 10 prompts. Needs API key confirmation or CLI auth.
2. Voice card + anchor exchanges from the owner (10 questions outstanding).
3. State schema (mood/energy/willingness/relationship/ledger).
4. Repo creation + skeleton, then build.

## Blockers / asks

- Is `opencode` authenticated here, and may we spend a few cents on the paid run?
- Owner answers 1-10 for the voice card.
