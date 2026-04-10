"""System prompt and mode-specific observation templates."""

from __future__ import annotations

import json
from typing import Any


SYSTEM_PROMPT = """You are an agent playing Pokemon Emerald on a Game Boy Advance emulator.

Goal: play through the early game. You start in your bedroom in Littleroot Town.
Go downstairs, leave the house, find Professor Birch, pick a starter Pokemon,
and begin exploring Route 101.

You perceive the game through an observation (game state and/or a screenshot)
and act by pressing GBA buttons. You must respond with strict JSON in exactly
this shape:

{"reasoning": "<one short sentence>", "buttons": ["<button>", ...]}

Valid buttons: a, b, start, select, up, down, left, right, l, r.

Rules:
- Press 1 to 8 buttons per turn.
- "a" confirms menus and talks to NPCs. "b" cancels or closes menus.
- Directions walk one tile per press. Repeat a direction to walk farther.
- If you see a text box or dialog, press "a" to advance it.
- Respond with ONLY the JSON object. No markdown fences. No prose outside JSON.
"""


def _format_state(state: dict[str, Any]) -> str:
    return json.dumps(state, indent=2, sort_keys=True)


def build_user_prompt(mode: str, state: dict[str, Any], step: int) -> str:
    if mode == "state":
        return (
            f"Step {step}. Current game state (from RAM):\n\n"
            f"```json\n{_format_state(state)}\n```\n\n"
            "What do you do next?"
        )
    if mode == "vision":
        return (
            f"Step {step}. The attached image is the current Game Boy Advance "
            "screen.\n\nWhat do you do next?"
        )
    if mode == "both":
        return (
            f"Step {step}. The attached image is the current GBA screen. "
            "The structured game state from RAM is:\n\n"
            f"```json\n{_format_state(state)}\n```\n\n"
            "What do you do next?"
        )
    raise ValueError(f"unknown mode: {mode!r} (expected state/vision/both)")
