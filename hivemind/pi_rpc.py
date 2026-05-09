from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from pathlib import Path
import json
import os

from .protocol import parse_json_line


@dataclass
class PiRpcProcess:
    session_dir: Path
    cwd: Path
    env: dict[str, str] = field(default_factory=dict)
    process: asyncio.subprocess.Process | None = None

    async def start(self) -> None:
        self.session_dir.mkdir(parents=True, exist_ok=True)
        env = os.environ.copy()
        env.update(self.env)
        env.setdefault("PI_CODING_AGENT_DIR", str(self.cwd / ".pi-agent"))
        self.process = await asyncio.create_subprocess_exec(
            "pi",
            "--mode",
            "rpc",
            "--session-dir",
            str(self.session_dir),
            cwd=str(self.cwd),
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
            env=env,
        )

    async def send(self, payload: dict) -> None:
        if self.process is None or self.process.stdin is None:
            return
        self.process.stdin.write((json.dumps(payload) + "\n").encode("utf-8"))
        await self.process.stdin.drain()

    async def close(self) -> None:
        if self.process is None:
            return
        if self.process.returncode is None:
            self.process.terminate()
            try:
                await asyncio.wait_for(self.process.wait(), timeout=3)
            except TimeoutError:
                self.process.kill()
        self.process = None

    async def events(self):
        if self.process is None or self.process.stdout is None:
            return
        while True:
            line = await self.process.stdout.readline()
            if not line:
                break
            event = parse_json_line(line.decode("utf-8", errors="replace"))
            if event is not None:
                yield event
