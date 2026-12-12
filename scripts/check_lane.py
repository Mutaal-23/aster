"""Verify the configured lanes with two tiny calls. Costs a fraction of a cent."""

from __future__ import annotations

import sys
import time

from aster.engine.lanes import LaneError, lane_from_env

PROMPT = "In one short sentence: what are you?"


def main() -> int:
    lane = lane_from_env()
    print(f"lane: {type(lane).__name__}")
    for mode in ("say", "think"):
        started = time.perf_counter()
        try:
            result = lane.reply(
                system="Answer briefly. No preamble.",
                messages=[{"role": "user", "content": PROMPT}],
                max_words=40,
                mode=mode,
            )
        except LaneError as exc:
            print(f"[{mode}] FAILED: {exc}")
            return 1
        ms = int((time.perf_counter() - started) * 1000)
        print(f"[{mode}] {result.model} {ms}ms usage={result.usage}")
        print(f"      {result.text!r}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
