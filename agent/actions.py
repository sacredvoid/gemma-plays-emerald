"""Parse and validate action JSON emitted by the model."""

from __future__ import annotations

import json
from dataclasses import dataclass, field

VALID_BUTTONS = {
    "a", "b", "start", "select",
    "up", "down", "left", "right",
    "l", "r",
}
MAX_BUTTONS_PER_STEP = 8


class ActionParseError(ValueError):
    """Raised when the model response cannot be turned into an AgentAction."""


@dataclass
class AgentAction:
    reasoning: str
    buttons: list[str] = field(default_factory=list)

    @property
    def is_noop(self) -> bool:
        return not self.buttons


NOOP_ACTION = AgentAction(reasoning="noop fallback", buttons=["b"])


def parse_action(raw: str) -> AgentAction:
    """Turn a raw model response string into an AgentAction.

    Tolerates a single layer of markdown code fences because small models
    sometimes emit them even when told not to. Anything else -> ActionParseError.
    """
    text = raw.strip()
    if text.startswith("```"):
        text = text.strip("`").strip()
        if text.lower().startswith("json"):
            text = text[4:].lstrip()
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ActionParseError(f"not valid JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise ActionParseError("top-level value is not a JSON object")

    reasoning = str(data.get("reasoning", "")).strip()
    raw_buttons = data.get("buttons", [])
    if not isinstance(raw_buttons, list):
        raise ActionParseError("'buttons' field is not a list")

    buttons: list[str] = []
    for b in raw_buttons[:MAX_BUTTONS_PER_STEP]:
        name = str(b).strip().lower()
        if name not in VALID_BUTTONS:
            raise ActionParseError(f"invalid button: {name!r}")
        buttons.append(name)

    return AgentAction(reasoning=reasoning, buttons=buttons)
