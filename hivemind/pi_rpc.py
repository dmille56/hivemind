from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from pathlib import Path
import json
import os
import shlex

from .protocol import parse_json_line


@dataclass
class PiRpcProcess:
    session_dir: Path
    cwd: Path
    env: dict[str, str] = field(default_factory=dict)
    process_name: str = "hivemind-worker"
    pi_binary: str = "pi"
    session_arg: str | None = None
    process: asyncio.subprocess.Process | None = None

    async def start(self) -> None:
        self.session_dir.mkdir(parents=True, exist_ok=True)
        env = os.environ.copy()
        env.update(self.env)
        env.setdefault("PI_CODING_AGENT_DIR", str(Path.home() / ".pi" / "agent"))
        command = "exec -a {} {} --mode rpc --session-dir {}".format(
            shlex.quote(self.process_name),
            shlex.quote(self.pi_binary),
            shlex.quote(str(self.session_dir)),
        )
        if self.session_arg:
            command += " --session {}".format(shlex.quote(self.session_arg))
        self.process = await asyncio.create_subprocess_shell(
            command,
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
