from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from pathlib import Path
import json
import os
import uuid
import time

from .animation import AnimationAsset, load_animation
from .config import AppConfig, ProfileConfig
from .pi_rpc import PiRpcProcess
from .protocol import TabSnapshot, indicator_for_state, now_ts
from .sound import SoundManager


@dataclass
class Tab:
    id: str
    title: str
    profile: str
    state: str = "new"
    session_id: str | None = None
    session_file: str | None = None
    last_error: str | None = None
    last_event_at: float = field(default_factory=now_ts)
    rpc: PiRpcProcess | None = None
    task: asyncio.Task | None = None


class HiveMindDaemon:
    def __init__(self, config: AppConfig) -> None:
        self.config = config
        self.config.state_dir.mkdir(parents=True, exist_ok=True)
        self.sound = SoundManager()
        self.animation = load_animation(config.animation_path)
        self.tabs: list[Tab] = []
        self.active_index = 0
        self.sidebar_visible = True
        self.hint_overlay_started_at: float = 0.0
        self.hint_overlay_until: float = 0.0
        self._server: asyncio.AbstractServer | None = None
        self._lock = asyncio.Lock()
        self._should_stop = asyncio.Event()
        self._client_tasks: set[asyncio.Task] = set()

    @property
    def socket_path(self) -> Path:
        return self.config.socket_path

    def _tab_session_dir(self, tab_id: str) -> Path:
        return self.config.state_dir / "sessions" / tab_id

    def _update_daemon_lock(self) -> None:
        lock_path = self.config.daemon_lock_path
        lock_path.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps({"pid": os.getpid(), "started_at": time.time()}).encode("utf-8")
        with lock_path.open("wb") as handle:
            handle.write(payload)

    async def start(self) -> None:
        self.config.state_dir.mkdir(parents=True, exist_ok=True)
        if not self.tabs:
            await self.new_tab()
        self._update_daemon_lock()
        if self.socket_path.exists():
            self.socket_path.unlink()
        self._server = await asyncio.start_unix_server(self._handle_client, path=str(self.socket_path))
        await self._should_stop.wait()
        await self.shutdown()

    async def shutdown(self) -> None:
        for tab in list(self.tabs):
            await self._stop_tab(tab)
        if self._server is not None:
            self._server.close()
            await self._server.wait_closed()
            self._server = None
        if self.socket_path.exists():
            self.socket_path.unlink()
        if self.config.daemon_lock_path.exists():
            self.config.daemon_lock_path.unlink()
        self.sound.stop_music()

    async def new_tab(self, title: str | None = None, profile: str | None = None, spawn_process: bool = True) -> Tab:
        tab_id = uuid.uuid4().hex[:8]
        profile_name = profile or self.config.default_profile
        profile_cfg = self.config.profile(profile_name)
        tab = Tab(id=tab_id, title=title or profile_cfg.title or f"tab-{len(self.tabs) + 1}", profile=profile_name)
        self.tabs.append(tab)
        if spawn_process:
            rpc = PiRpcProcess(
                session_dir=self._tab_session_dir(tab_id),
                cwd=self.config.root_dir,
                process_name=f"hivemind-worker:{tab_id}",
            )
            tab.rpc = rpc
            await rpc.start()
            tab.task = asyncio.create_task(self._watch_tab(tab))
        self.active_index = len(self.tabs) - 1
        self._apply_profile_audio(tab, "create")
        return tab

    async def _watch_tab(self, tab: Tab) -> None:
        assert tab.rpc is not None
        try:
            async for event in tab.rpc.events():
                await self._handle_event(tab, event)
        except Exception as exc:
            tab.state = "error"
            tab.last_error = str(exc)
            tab.last_event_at = now_ts()

    async def _handle_event(self, tab: Tab, event: dict) -> None:
        tab.last_event_at = now_ts()
        event_type = event.get("type")
        if event_type == "session":
            tab.session_id = event.get("id")
            tab.session_file = event.get("sessionFile")
            tab.state = "idle"
        elif event_type == "agent_start":
            tab.state = "busy"
        elif event_type in {"tool_execution_start", "tool_execution_update", "tool_execution_end"}:
            tab.state = "tool"
        elif event_type == "queue_update":
            tab.state = "busy"
        elif event_type == "extension_ui_request":
            tab.state = "requesting_permissions"
        elif event_type == "agent_end":
            tab.state = "idle"
            self._apply_profile_audio(tab, "finish")
        elif event_type == "extension_error":
            tab.state = "error"
            tab.last_error = event.get("error")
        elif event_type == "compaction_start":
            tab.state = "busy"
        elif event_type == "compaction_end":
            tab.state = "idle"

    def _apply_profile_audio(self, tab: Tab, action: str) -> None:
        profile = self.config.profile(tab.profile)
        if action == "create":
            self.sound.play_sound(profile.create_sound)
            if profile.music_path:
                self.sound.start_music(profile.music_path)
        elif action == "select":
            self.sound.play_sound(profile.select_sound)
        elif action == "delete":
            self.sound.play_sound(profile.delete_sound)
        elif action == "finish":
            self.sound.play_sound(profile.finish_sound)

    async def prompt(self, text: str) -> None:
        tab = self.active_tab()
        if tab.rpc is None:
            return
        await tab.rpc.send({"type": "prompt", "message": text})

    def active_tab(self) -> Tab:
        return self.tabs[self.active_index]

    async def select_tab(self, index: int) -> None:
        if not self.tabs:
            return
        self.active_index = index % len(self.tabs)
        self._apply_profile_audio(self.active_tab(), "select")

    async def next_tab(self) -> None:
        await self.select_tab(self.active_index + 1)

    async def prev_tab(self) -> None:
        await self.select_tab(self.active_index - 1)

    async def delete_tab(self, index: int | None = None) -> None:
        if not self.tabs:
            return
        index = self.active_index if index is None else index
        index = max(0, min(index, len(self.tabs) - 1))
        tab = self.tabs.pop(index)
        await self._stop_tab(tab)
        self._apply_profile_audio(tab, "delete")
        if not self.tabs:
            await self.new_tab()
            return
        self.active_index = min(index, len(self.tabs) - 1)
        self._apply_profile_audio(self.active_tab(), "select")

    async def _stop_tab(self, tab: Tab) -> None:
        if tab.task is not None:
            tab.task.cancel()
            try:
                await tab.task
            except asyncio.CancelledError:
                pass
            except Exception:
                pass
        if tab.rpc is not None:
            await tab.rpc.close()

    async def toggle_sidebar(self) -> None:
        self.sidebar_visible = not self.sidebar_visible

    def snapshot(self) -> dict:
        tabs = [
            TabSnapshot(
                id=tab.id,
                title=tab.title,
                profile=tab.profile,
                state=self._effective_state(tab),
                last_event_at=tab.last_event_at,
                session_id=tab.session_id,
                session_file=tab.session_file,
                last_error=tab.last_error,
            ).__dict__
            for tab in self.tabs
        ]
        return {
            "sidebar_visible": self.sidebar_visible,
            "hint_overlay_started_at": self.hint_overlay_started_at,
            "hint_overlay_until": self.hint_overlay_until,
            "active_index": self.active_index,
            "tabs": tabs,
            "animation": {
                "width": self.animation.width,
                "height": self.animation.height,
                "frames": [{"lines": frame.lines, "delay_ms": frame.delay_ms} for frame in self.animation.frames],
            },
        }

    def _effective_state(self, tab: Tab) -> str:
        if tab.state == "idle" and (now_ts() - tab.last_event_at) > self.config.profile(tab.profile).stale_after_seconds:
            return "stale"
        return tab.state

    async def handle_command(self, command: str, payload: dict | None = None) -> dict:
        payload = payload or {}
        async with self._lock:
            if command == "state":
                return {"ok": True, "state": self.snapshot()}
            if command == "toggle":
                await self.toggle_sidebar()
                return {"ok": True, "state": self.snapshot()}
            if command == "hints":
                self.hint_overlay_started_at = now_ts()
                self.hint_overlay_until = self.hint_overlay_started_at + 8
                return {"ok": True, "state": self.snapshot()}
            if command == "shutdown":
                self._should_stop.set()
                return {"ok": True}
            if command == "next":
                await self.next_tab()
                return {"ok": True, "state": self.snapshot()}
            if command == "prev":
                await self.prev_tab()
                return {"ok": True, "state": self.snapshot()}
            if command == "select":
                await self.select_tab(int(payload.get("index", 0)))
                return {"ok": True, "state": self.snapshot()}
            if command == "new":
                await self.new_tab(payload.get("title"), payload.get("profile"))
                return {"ok": True, "state": self.snapshot()}
            if command == "delete":
                await self.delete_tab(payload.get("index"))
                return {"ok": True, "state": self.snapshot()}
            if command == "prompt":
                await self.prompt(str(payload.get("message", "")))
                return {"ok": True}
            return {"ok": False, "error": f"unknown command: {command}"}

    async def _handle_client(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            while True:
                line = await reader.readline()
                if not line:
                    break
                request = json.loads(line.decode("utf-8"))
                response = await self.handle_command(request.get("command", ""), request.get("payload"))
                writer.write((json.dumps(response) + "\n").encode("utf-8"))
                await writer.drain()
        finally:
            writer.close()
            await writer.wait_closed()


async def daemon_main(config: AppConfig) -> None:
    daemon = HiveMindDaemon(config)
    await daemon.start()
