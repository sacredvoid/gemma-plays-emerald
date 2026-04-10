"""Minimal async client for the Ollama /api/chat endpoint with image support."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import httpx


@dataclass
class OllamaReply:
    content: str
    prompt_eval_count: int
    eval_count: int
    total_duration_ns: int

    @property
    def tokens_in(self) -> int:
        return self.prompt_eval_count

    @property
    def tokens_out(self) -> int:
        return self.eval_count


class OllamaClient:
    def __init__(
        self,
        model: str,
        base_url: str = "http://127.0.0.1:11434",
        timeout: float = 300.0,
    ) -> None:
        self.model = model
        self.base_url = base_url.rstrip("/")
        self._client = httpx.AsyncClient(timeout=timeout)

    async def close(self) -> None:
        await self._client.aclose()

    async def chat(
        self,
        *,
        system: str,
        user: str,
        image_b64: str | None = None,
        json_format: bool = True,
    ) -> OllamaReply:
        user_message: dict[str, Any] = {"role": "user", "content": user}
        if image_b64 is not None:
            user_message["images"] = [image_b64]

        payload: dict[str, Any] = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system},
                user_message,
            ],
            "stream": False,
        }
        if json_format:
            payload["format"] = "json"

        resp = await self._client.post(f"{self.base_url}/api/chat", json=payload)
        resp.raise_for_status()
        data = resp.json()
        message = data.get("message") or {}
        return OllamaReply(
            content=str(message.get("content", "")),
            prompt_eval_count=int(data.get("prompt_eval_count", 0)),
            eval_count=int(data.get("eval_count", 0)),
            total_duration_ns=int(data.get("total_duration", 0)),
        )
