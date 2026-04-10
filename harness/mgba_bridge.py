"""Async TCP client for the mGBA Lua bridge (scripts/lua/bridge.lua).

Protocol: line-oriented ASCII, tab-separated fields. Request:
    <CMD>\t<ARG1>\t<ARG2>...\n
Response:
    OK\t<VAL1>\t<VAL2>...\n    or    ERR\t<MESSAGE>\n
"""

from __future__ import annotations

import asyncio
from typing import Sequence


class BridgeError(RuntimeError):
    """Raised when the Lua bridge returns an error or the connection drops."""


class MGBABridge:
    def __init__(self, host: str = "127.0.0.1", port: int = 8888) -> None:
        self.host = host
        self.port = port
        self._reader: asyncio.StreamReader | None = None
        self._writer: asyncio.StreamWriter | None = None

    async def connect(self) -> None:
        self._reader, self._writer = await asyncio.open_connection(self.host, self.port)

    async def close(self) -> None:
        if self._writer is not None:
            self._writer.close()
            try:
                await self._writer.wait_closed()
            except Exception:
                pass
        self._reader = None
        self._writer = None

    async def _send(self, *parts: str) -> list[str]:
        if self._writer is None or self._reader is None:
            raise BridgeError("bridge not connected")
        line = "\t".join(parts) + "\n"
        self._writer.write(line.encode("ascii"))
        await self._writer.drain()
        raw = await self._reader.readline()
        if not raw:
            raise BridgeError("bridge closed the connection")
        resp = raw.decode("ascii").rstrip("\n").split("\t")
        if resp[0] == "OK":
            return resp[1:]
        raise BridgeError("bridge error: " + "\t".join(resp[1:]))

    async def ping(self) -> str:
        resp = await self._send("PING")
        return resp[0] if resp else ""

    async def read_u8(self, addr: int) -> int:
        resp = await self._send("R8", f"{addr:x}")
        return int(resp[0], 16)

    async def read_u16(self, addr: int) -> int:
        resp = await self._send("R16", f"{addr:x}")
        return int(resp[0], 16)

    async def read_u32(self, addr: int) -> int:
        resp = await self._send("R32", f"{addr:x}")
        return int(resp[0], 16)

    async def read_bytes(self, addr: int, length: int) -> bytes:
        resp = await self._send("RN", f"{addr:x}", str(length))
        return bytes.fromhex(resp[0])

    async def screenshot(self, path: str) -> str:
        resp = await self._send("SCREEN", path)
        return resp[0] if resp else path

    async def press(
        self,
        buttons: Sequence[str],
        hold_frames: int = 10,
        release_frames: int = 5,
    ) -> None:
        spec = ",".join(buttons) if buttons else "-"
        await self._send("PRESS", spec, str(hold_frames), str(release_frames))

    async def wait(self, frames: int) -> None:
        await self._send("WAIT", str(frames))
