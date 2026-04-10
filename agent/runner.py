"""Main agent runner: observe, think, act, log."""

from __future__ import annotations

import argparse
import asyncio
import json
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from agent.actions import NOOP_ACTION, ActionParseError, AgentAction, parse_action
from agent.ollama_client import OllamaClient
from agent.prompts import SYSTEM_PROMPT, build_user_prompt
from harness.mgba_bridge import MGBABridge
from harness.ram_reader import read_state
from harness.screen import image_to_base64, load_png


VALID_MODES = {"state", "vision", "both"}


@dataclass
class StepRecord:
    step: int
    mode: str
    model: str
    state: dict[str, Any]
    action: dict[str, Any]
    tokens_in: int
    tokens_out: int
    latency_ms: float
    malformed: bool


async def run_agent(
    *,
    model: str,
    mode: str,
    steps: int,
    run_name: str,
    bridge_host: str = "127.0.0.1",
    bridge_port: int = 8888,
    screenshot_path: str = "/tmp/mgba_gpe_screen.png",
    press_hold: int = 10,
    press_release: int = 5,
) -> Path:
    if mode not in VALID_MODES:
        raise ValueError(f"mode must be one of {sorted(VALID_MODES)}, got {mode!r}")

    run_dir = Path("runs") / f"{int(time.time())}_{model.replace(':', '-')}_{mode}_{run_name}"
    run_dir.mkdir(parents=True, exist_ok=True)
    log_path = run_dir / "steps.jsonl"

    bridge = MGBABridge(host=bridge_host, port=bridge_port)
    await bridge.connect()
    client = OllamaClient(model=model)

    game_title = await bridge.ping()
    print(f"[runner] connected to bridge, game={game_title!r}")
    print(
        f"[runner] model={model} mode={mode} steps={steps} run_dir={run_dir}"
    )

    malformed_streak = 0
    try:
        for step in range(1, steps + 1):
            step_start = time.perf_counter()

            state_obj = await read_state(bridge)
            state_dict = state_obj.to_dict()

            image_b64: str | None = None
            if mode in {"vision", "both"}:
                await bridge.screenshot(screenshot_path)
                img = load_png(screenshot_path)
                image_b64 = image_to_base64(img)

            user_prompt = build_user_prompt(mode, state_dict, step)

            action: AgentAction = NOOP_ACTION
            tokens_in = 0
            tokens_out = 0
            malformed = False

            try:
                reply = await client.chat(
                    system=SYSTEM_PROMPT,
                    user=user_prompt,
                    image_b64=image_b64,
                    json_format=True,
                )
                tokens_in = reply.tokens_in
                tokens_out = reply.tokens_out
                try:
                    action = parse_action(reply.content)
                except ActionParseError as parse_err:
                    malformed = True
                    retry_prompt = (
                        user_prompt
                        + "\n\nYour last response was not valid JSON in the "
                        + f"required shape. Error: {parse_err}. Respond with "
                        + 'ONLY a JSON object like '
                        + '{"reasoning": "...", "buttons": ["a"]}.'
                    )
                    try:
                        reply2 = await client.chat(
                            system=SYSTEM_PROMPT,
                            user=retry_prompt,
                            image_b64=image_b64,
                            json_format=True,
                        )
                        tokens_in += reply2.tokens_in
                        tokens_out += reply2.tokens_out
                        action = parse_action(reply2.content)
                    except Exception:
                        action = NOOP_ACTION
            except Exception as exc:
                print(f"[runner] step {step}: model call failed: {exc}")
                malformed = True
                action = NOOP_ACTION

            if action.buttons:
                await bridge.press(
                    action.buttons,
                    hold_frames=press_hold,
                    release_frames=press_release,
                )
            else:
                await bridge.wait(10)

            latency_ms = (time.perf_counter() - step_start) * 1000.0

            record = StepRecord(
                step=step,
                mode=mode,
                model=model,
                state=state_dict,
                action=asdict(action),
                tokens_in=tokens_in,
                tokens_out=tokens_out,
                latency_ms=latency_ms,
                malformed=malformed,
            )
            with log_path.open("a") as f:
                f.write(json.dumps(asdict(record)) + "\n")

            if malformed:
                malformed_streak += 1
            else:
                malformed_streak = 0

            if step % 10 == 0 or step == 1:
                m = state_dict["map"]
                print(
                    f"[runner] step {step:4d} | map {m['group']}.{m['num']}"
                    f" ({m['x']},{m['y']}) | buttons={action.buttons}"
                    f" | {latency_ms:.0f}ms"
                )

            if malformed_streak >= 10:
                print("[runner] 10 malformed responses in a row, aborting")
                break
    finally:
        await client.close()
        await bridge.close()

    print(f"[runner] done. log at {log_path}")
    return run_dir


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", default="gemma4:e4b")
    parser.add_argument(
        "--mode", default="both", choices=sorted(VALID_MODES)
    )
    parser.add_argument("--steps", type=int, default=500)
    parser.add_argument("--run-name", default="unnamed")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8888)
    args = parser.parse_args()

    asyncio.run(
        run_agent(
            model=args.model,
            mode=args.mode,
            steps=args.steps,
            run_name=args.run_name,
            bridge_host=args.host,
            bridge_port=args.port,
        )
    )


if __name__ == "__main__":
    main()
