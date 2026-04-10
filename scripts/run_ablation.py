"""Run the full 2x3 ablation matrix.

Assumes the mGBA Lua bridge is running and you have a save state loaded to a
consistent starting point between cells. Between cells, manually reload your
save state (savestate management is a polish item).
"""

from __future__ import annotations

import argparse
import asyncio
import sys
import time
from pathlib import Path

# Allow running as `python scripts/run_ablation.py` from repo root.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from agent.runner import run_agent  # noqa: E402


MODELS = ["gemma4:e2b", "gemma4:e4b"]
MODES = ["state", "vision", "both"]


async def main(steps: int, run_name: str, pause_seconds: float) -> None:
    for model in MODELS:
        for mode in MODES:
            header = f"\n=== {model} / {mode} ==="
            print(header)
            try:
                await run_agent(
                    model=model,
                    mode=mode,
                    steps=steps,
                    run_name=f"ablation-{run_name}",
                )
            except Exception as exc:
                print(f"[ablation] {model}/{mode} failed: {exc}")
            if pause_seconds > 0:
                print(
                    f"[ablation] pausing {pause_seconds:.0f}s -- reload save "
                    "state in mGBA before the next cell starts"
                )
                await asyncio.sleep(pause_seconds)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--steps", type=int, default=500)
    parser.add_argument(
        "--run-name",
        default=time.strftime("%Y%m%d-%H%M%S"),
    )
    parser.add_argument(
        "--pause",
        type=float,
        default=15.0,
        help="seconds to pause between cells so you can reload the save state",
    )
    args = parser.parse_args()
    asyncio.run(main(args.steps, args.run_name, args.pause))
