from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from pathlib import Path
import json
import os
import sys
import uuid
import time
import shlex
from typing import Any

from .animation import AnimationAsset, load_animation
from .config import AppConfig, ProfileConfig
from .protocol import TabSnapshot, indicator_for_state, now_ts
from .pi_rpc import PiRpcProcess
from .sound import SoundManager
from . import tmux as tmux_utils


def _dlog(msg: str) -> None:
    # Opt-in debug logging: set HIVEMIND_DEBUG=1 to enable.
    if os.getenv("HIVEMIND_DEBUG") == "1":
        print(f"[hivemind daemon] {msg}", file=sys.stderr, flush=True)


def _warn_missing_audio_assets(config: AppConfig) -> None:
    missing: dict[Path, list[str]] = {}
    audio_fields = (
        "create_sound",
        "select_sound",
        "delete_sound",
        "finish_sound",
        "permission_request_sound",
    )

    for profile in config.profiles.values():
        for field_name in audio_fields:
            path = getattr(profile, field_name)
            if path is None or path.exists():
                continue
            missing.setdefault(path, []).append(f"{profile.name}.{field_name}")

    if config.music_path is not None and not config.music_path.exists():
        missing.setdefault(config.music_path, []).append("music_path")
    elif config.music_path is None:
        for profile in config.profiles.values():
            path = profile.music_path
            if path is None or path.exists():
                continue
            missing.setdefault(path, []).append(f"{profile.name}.music_path")

    if not missing:
        return

    parts = []
    for path in sorted(missing, key=lambda p: str(p)):
        refs = ", ".join(sorted(missing[path]))
        parts.append(f"{path} ({refs})")
    print("[hivemind daemon] warning: missing audio assets: " + "; ".join(parts), file=sys.stderr, flush=True)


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
    last_activity_at: float = field(default_factory=now_ts)
    pane_id: str | None = None
    interactive_started: bool = False
    unread_count: int = 0
    recent_events: list[dict[str, Any]] = field(default_factory=list)
    rpc: PiRpcProcess | None = None
    task: asyncio.Task | None = None
    session_task: asyncio.Task | None = None
    idle_debounce_task: asyncio.Task | None = None
    pane_task: asyncio.Task | None = None


class HiveMindDaemon:
    def __init__(self, config: AppConfig) -> None:
        self.config = config
        self.config.state_dir.mkdir(parents=True, exist_ok=True)
        self.sound = SoundManager()
        _warn_missing_audio_assets(self.config)
        self.animation = load_animation(config.animation_path)
        self.tabs: list[Tab] = []
        self.active_index = 0
        self.sidebar_visible = True
        self.hint_overlay_started_at: float = 0.0
        self.hint_overlay_until: float = 0.0
        self._server: asyncio.AbstractServer | None = None
        self._lock = asyncio.Lock()
        self._should_stop = asyncio.Event()
        self._watchers: set[asyncio.StreamWriter] = set()
        # Pane id to use as the split target for newly created tab panes.
        # Set from first `new` tab request coming from tmux/terminal context.
        # In the new layout this is an offscreen “parking” pane.
        self.agents_anchor_pane_id: str | None = None

        # tmux session scope (injected by tmux wrapper). Used to avoid
        # rediscovering panes in other tmux sessions when repairing layout.
        self.session_id: str | None = os.environ.get("HM_TMUX_SESSION_ID")

    def _ensure_parking_anchor(self, anchor_pane_id: str | None) -> str:
        if self.agents_anchor_pane_id is not None:
            # Cached anchor can become stale after a pane/window collapse.
            # Validate before reusing.
            if tmux_utils.pane_exists(self.agents_anchor_pane_id) and not tmux_utils.pane_is_dead(self.agents_anchor_pane_id):
                return self.agents_anchor_pane_id
            self.agents_anchor_pane_id = None
        anchor = tmux_utils.ensure_parking_anchor_pane(anchor_pane_id=anchor_pane_id)
        if not anchor:
            raise RuntimeError("Missing tmux parking anchor pane id for new tab")
        self.agents_anchor_pane_id = anchor
        return anchor

    def _select_pane_as_visible(self, pane_id: str) -> None:
        """Make `pane_id` the currently visible right-side content pane.

        If the sidebar is open and we have a tracked content slot, we swap panes so
        that only the selected tab is visible to the user.
        """
        state_dir = self.config.state_dir

        sidebar_pane = tmux_utils.read_sidebar_pane_id(state_dir)
        if sidebar_pane is None:
            # sidebar.pane can go stale if the sidebar pane was recreated or
            # its pane id changed. Rediscover by title before giving up.
            sidebar_pane = tmux_utils.discover_pane_id_by_title(
                tmux_utils.SIDEBAR_PANE_TITLE, session_id=self.session_id
            )
            if sidebar_pane:
                _dlog("layout repair: rediscovered sidebar pane_id=" + sidebar_pane)
                # Keep sidebar.pane in sync for future selections.
                (state_dir / "sidebar.pane").write_text(sidebar_pane + "\n", encoding="utf-8")

        if sidebar_pane is None:
            # Try to recreate the sidebar if it exists but the id file drifted,
            # or if the sidebar pane was destroyed.
            _dlog("layout repair: recreating sidebar pane")
            tmux_utils.toggle_sidebar_pane(
                self.config.sidebar_width,
                state_dir,
                session_id=self.session_id,
            )
            sidebar_pane = tmux_utils.read_sidebar_pane_id(state_dir)

        if sidebar_pane is None:
            # If we can't even find the sidebar pane, fall back to focusing the
            # selected pane.
            _dlog("layout repair: no sidebar pane found; focusing pane_id=" + pane_id)
            tmux_utils.select_pane(pane_id)
            return

        content_pane = tmux_utils.read_content_pane_id(state_dir)
        if content_pane is not None:
            sidebar_window = tmux_utils.pane_window_id(sidebar_pane)
            content_window = tmux_utils.pane_window_id(content_pane)
            if sidebar_window is None or content_window is None or content_window != sidebar_window:
                _dlog(
                    "layout repair: tracked content pane stale pane_id="
                    + str(content_pane)
                    + " sidebar_window="
                    + str(sidebar_window)
                    + " content_window="
                    + str(content_window)
                )
                content_pane = None
        if content_pane is None:
            # If the tracked content pane died/deleted, infer the current
            # non-sidebar pane in the sidebar window.
            content_pane = tmux_utils.infer_content_pane_id_from_sidebar(sidebar_pane)
            if content_pane:
                _dlog("layout repair: inferred content pane_id=" + content_pane)
                tmux_utils.write_content_pane_id(state_dir, content_pane)

        if content_pane is None:
            # Layout can collapse when the previously-visible pane exits.
            # Recreate a placeholder content pane next to the sidebar so
            # swap-pane has a stable target.
            content_pane = tmux_utils.create_content_placeholder_pane(sidebar_pane, self.config.sidebar_width)
            if content_pane:
                _dlog("layout repair: created placeholder content pane_id=" + content_pane)
                tmux_utils.write_content_pane_id(state_dir, content_pane)

        if content_pane is None or content_pane == pane_id:
            _dlog("layout repair: focusing selected pane_id=" + pane_id)
            tmux_utils.select_pane(pane_id)
            return

        _dlog(
            "layout repair: swapping content_pane_id="
            + str(content_pane)
            + " with selected pane_id="
            + pane_id
        )
        rc = tmux_utils.swap_panes(content_pane, pane_id)
        if rc == 0:
            return

        # Fallback: at least focus the selected pane.
        _dlog("layout repair: swap failed rc=" + str(rc) + "; focusing pane_id=" + pane_id)
        tmux_utils.select_pane(pane_id)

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

    def _profile_for_tab(self, tab: Tab) -> ProfileConfig:
        return self.config.profile(tab.profile)

    def _tab_music_path(self, tab: Tab) -> Path | None:
        return self.config.music_path or self._profile_for_tab(tab).music_path

    def _active_profile(self) -> ProfileConfig:
        if not self.tabs:
            return self.config.profile()
        return self._profile_for_tab(self.active_tab())

    def _record_tab_event(
        self,
        tab: Tab,
        event_type: str,
        summary: str,
        *,
        count_unread: bool = False,
        timestamp: float | None = None,
    ) -> None:
        event = {
            "type": event_type,
            "summary": summary,
            "timestamp": timestamp if timestamp is not None else now_ts(),
        }
        tab.recent_events.append(event)
        max_events = 8
        if len(tab.recent_events) > max_events:
            tab.recent_events[:] = tab.recent_events[-max_events:]
        if count_unread and self.tabs and tab is not self.active_tab():
            tab.unread_count += 1

    def _summarize_event(self, event_type: str, event: dict[str, Any]) -> str:
        if event_type == "session":
            session_file = event.get("sessionFile") or event.get("session_file") or event.get("id")
            return f"Session ready: {session_file or '-'}"
        if event_type == "agent_start":
            return "Agent started"
        if event_type == "queue_update":
            return "Queue updated"
        if event_type == "agent_end":
            return "Agent finished"
        if event_type == "compaction_start":
            return "Compaction started"
        if event_type == "compaction_end":
            return "Compaction finished"
        if event_type == "extension_ui_request":
            reason = event.get("reason") or event.get("message") or event.get("tool") or event.get("name")
            return f"Permission requested: {reason or 'action needed'}"
        if event_type == "extension_error":
            error = event.get("error") or event.get("message")
            return f"Error: {error or 'unknown'}"
        if event_type == "tool_execution_start":
            tool_name = event.get("tool") or event.get("toolName") or event.get("name")
            return f"Tool started: {tool_name or 'tool'}"
        if event_type == "tool_execution_update":
            tool_name = event.get("tool") or event.get("toolName") or event.get("name")
            return f"Tool updated: {tool_name or 'tool'}"
        if event_type == "tool_execution_end":
            tool_name = event.get("tool") or event.get("toolName") or event.get("name")
            return f"Tool finished: {tool_name or 'tool'}"
        return event_type.replace("_", " ").capitalize()

    def _summarize_session_entry(self, entry: dict[str, Any]) -> tuple[str, str]:
        entry_type = entry.get("type") or "entry"
        if entry_type == "session":
            return "session", f"Session ready: {entry.get('id') or '-'}"
        if entry_type == "message":
            msg = entry.get("message") or {}
            role = str(msg.get("role") or "message")
            content = msg.get("content")
            if isinstance(content, str) and content.strip():
                return f"message:{role}", f"{role.capitalize()}: {truncate(content.strip().replace(chr(10), ' '), 80)}"
            return f"message:{role}", f"{role.capitalize()} message"
        if entry_type == "compaction":
            return "compaction", "Compaction recorded"
        return str(entry_type), f"{str(entry_type).replace('_', ' ').capitalize()} recorded"

    async def _broadcast_state(self) -> None:
        if not self._watchers:
            return
        _dlog(
            "broadcast_state watchers="
            + str(len(self._watchers))
            + " tabs="
            + str(len(self.tabs))
            + " active_index="
            + str(self.active_index)
        )
        message = (json.dumps({"event": "state", "state": self.snapshot()}) + "\n").encode("utf-8")
        dead: set[asyncio.StreamWriter] = set()
        for writer in list(self._watchers):
            try:
                writer.write(message)
                await writer.drain()
            except Exception:
                dead.add(writer)
        self._watchers.difference_update(dead)

    async def _sync_music(self) -> None:
        if not self.config.music_enabled or not self.tabs:
            self.sound.stop_music()
            return
        self.sound.start_music(
            self._tab_music_path(self.active_tab()),
            enabled=self.config.music_enabled,
            volume=self.config.music_volume,
        )

    def _tab_snapshot(self, tab: Tab) -> TabSnapshot:
        profile = self._profile_for_tab(tab)
        session_name = Path(tab.session_file).name if tab.session_file else tab.session_id
        return TabSnapshot(
            id=tab.id,
            title=tab.title,
            profile=tab.profile,
            model=profile.model,
            provider=profile.provider,
            pane_id=tab.pane_id,
            state=self._effective_state(tab),
            last_event_at=tab.last_event_at,
            session_name=session_name,
            session_id=tab.session_id,
            session_file=tab.session_file,
            last_error=tab.last_error,
            unread_count=tab.unread_count,
            recent_events=list(tab.recent_events),
        )

    async def start(self) -> None:
        self.config.state_dir.mkdir(parents=True, exist_ok=True)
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
        for writer in list(self._watchers):
            try:
                writer.close()
                await writer.wait_closed()
            except Exception:
                pass
        self._watchers.clear()
        if self.socket_path.exists():
            self.socket_path.unlink()
        if self.config.daemon_lock_path.exists():
            self.config.daemon_lock_path.unlink()
        self.sound.stop_music()

    async def new_tab(
        self,
        title: str | None = None,
        profile: str | None = None,
        spawn_process: bool = True,
        anchor_pane_id: str | None = None,
    ) -> Tab:
        tab_id = uuid.uuid4().hex[:8]
        profile_name = profile or self.config.default_profile
        profile_cfg = self.config.profile(profile_name)
        tab = Tab(id=tab_id, title=title or profile_cfg.title or f"tab-{len(self.tabs) + 1}", profile=profile_name)
        self.tabs.append(tab)
        _dlog(
            "new_tab appended tab_id="
            + tab_id
            + " profile="
            + str(profile_name)
            + " spawn_process="
            + str(spawn_process)
        )
        if spawn_process:
            anchor = self._ensure_parking_anchor(anchor_pane_id)

            session_dir = self._tab_session_dir(tab_id)
            session_dir.mkdir(parents=True, exist_ok=True)

            profile_cfg = self._profile_for_tab(tab)
            pi_argv: list[str] = [
                "pi",
                "--session-dir",
                str(session_dir),
            ]
            if profile_cfg.provider:
                pi_argv.extend(["--provider", str(profile_cfg.provider)])
            if profile_cfg.model:
                pi_argv.extend(["--model", str(profile_cfg.model)])

            # Ensure the tmux pane exits promptly when `pi` returns.
            # (We avoid `exec` so the shell can exit after `pi` ends.)
            shell_cmd = "env PI_CODING_AGENT_DIR={} {}; rc=$?; exit $rc".format(
                shlex.quote(str(self.config.pi_config_dir)),
                " ".join(shlex.quote(a) for a in pi_argv),
            )

            rc, pane_id, tmux_stderr = tmux_utils.split_agent_pane(
                from_pane_id=anchor,
                title=tab.title,
                command=["bash", "-lc", shell_cmd],
                cwd=str(self.config.root_dir),
            )
            if rc != 0 or not pane_id:
                # Roll back the tab we optimistically appended.
                # This prevents a pane-creation failure from leaving a ghost tab.
                _dlog(
                    "new_tab split_agent_pane failed tab_id="
                    + tab_id
                    + " rc="
                    + str(rc)
                    + " pane_id="
                    + str(pane_id)
                )
                try:
                    self.tabs.remove(tab)
                except ValueError:
                    pass
                if self.tabs:
                    self.active_index = min(self.active_index, len(self.tabs) - 1)
                else:
                    self.active_index = 0
                if tmux_stderr:
                    raise RuntimeError(f"Failed to create tmux agent pane (rc={rc}): {tmux_stderr}")
                raise RuntimeError(f"Failed to create tmux agent pane (rc={rc})")
            tab.pane_id = pane_id
            _dlog("new_tab created pane_id=" + str(pane_id) + " tab_id=" + tab_id)
            tab.last_event_at = now_ts()
            tab.last_activity_at = tab.last_event_at

            tab.interactive_started = True

            tab.state = "new"
            tab.session_task = asyncio.create_task(self._watch_session_jsonl(tab, session_dir=session_dir))
            tab.pane_task = asyncio.create_task(self._watch_pane(tab))

            # Ensure the newly created agent pane becomes the active interaction target.
            self._select_pane_as_visible(pane_id)
        self.active_index = len(self.tabs) - 1
        self._apply_profile_audio(tab, "create")
        await self._sync_music()
        await self._broadcast_state()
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
            await self._broadcast_state()

    def _schedule_idle_debounce(self, tab: Tab, scheduled_at: float) -> None:
        if tab.idle_debounce_task is not None and not tab.idle_debounce_task.done():
            tab.idle_debounce_task.cancel()

        async def _debounce() -> None:
            try:
                await asyncio.sleep(2.5)
                if tab.state == "busy" and tab.last_event_at == scheduled_at:
                    tab.state = "idle"
                    tab.last_event_at = now_ts()
                    await self._broadcast_state()
            except asyncio.CancelledError:
                pass

        tab.idle_debounce_task = asyncio.create_task(_debounce())

    def _apply_session_jsonl_entry(self, tab: Tab, entry: dict[str, Any], *, count_unread: bool = False) -> bool:
        """Update tab state based on a single session JSONL entry.

        Interactive PI writes conversation entries to the session JSONL.
        We treat any newly written assistant/tool entries as "busy".
        """
        entry_type = entry.get("type")
        event_type, summary = self._summarize_session_entry(entry)

        if entry_type == "session":
            tab.session_id = entry.get("id") or tab.session_id
            if tab.state == "new":
                tab.state = "idle"
            self._record_tab_event(tab, event_type, summary, count_unread=count_unread)
            return True

        if entry_type == "message":
            msg = entry.get("message") or {}
            role = msg.get("role")

            if role in {"assistant", "toolResult"}:
                tab.state = "busy"
                tab.last_event_at = now_ts()
                tab.last_activity_at = tab.last_event_at
                self._schedule_idle_debounce(tab, tab.last_event_at)
                self._record_tab_event(tab, event_type, summary, count_unread=count_unread)
                return True

            if role == "user":
                tab.state = "idle"
                tab.last_event_at = now_ts()
                self._record_tab_event(tab, event_type, summary, count_unread=count_unread)
                return True

        if entry_type == "compaction":
            tab.state = "busy"
            tab.last_event_at = now_ts()
            tab.last_activity_at = tab.last_event_at
            self._schedule_idle_debounce(tab, tab.last_event_at)
            self._record_tab_event(tab, event_type, summary, count_unread=count_unread)
            return True

        return False

    async def _watch_session_jsonl(self, tab: Tab, session_dir: Path) -> None:
        current_path: Path | None = None
        pos: int = 0

        while not self._should_stop.is_set():
            if tab.pane_id is None:
                return

            jsonl_files = sorted(session_dir.glob("**/*.jsonl"), key=lambda p: p.stat().st_mtime)
            latest = jsonl_files[-1] if jsonl_files else None
            if latest is None:
                await asyncio.sleep(0.25)
                continue

            if current_path is None or latest != current_path:
                current_path = latest
                pos = 0
                tab.session_file = str(current_path)
                # Initial load: apply existing entries so we don't remain "new".
                with current_path.open("r", encoding="utf-8", errors="replace") as f:
                    for line in f:
                        line = line.strip()
                        if not line:
                            continue
                        try:
                            entry = json.loads(line)
                        except json.JSONDecodeError:
                            continue
                        self._apply_session_jsonl_entry(tab, entry, count_unread=False)
                    pos = f.tell()
                await self._broadcast_state()
                await asyncio.sleep(0.05)
                continue

            try:
                size = current_path.stat().st_size
            except OSError:
                current_path = None
                pos = 0
                await asyncio.sleep(0.25)
                continue

            if size <= pos:
                await asyncio.sleep(0.15)
                continue

            with current_path.open("r", encoding="utf-8", errors="replace") as f:
                f.seek(pos)
                while True:
                    line = f.readline()
                    if not line:
                        break
                    pos = f.tell()
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        entry = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    self._apply_session_jsonl_entry(tab, entry, count_unread=True)
            await self._broadcast_state()

            await asyncio.sleep(0.05)

    async def _watch_pane(self, tab: Tab) -> None:
        # When the interactive pi pane is killed manually, close the tab immediately.
        _dlog("_watch_pane start tab_id=" + tab.id + " pane_id=" + str(tab.pane_id))
        debug_enabled = os.getenv("HIVEMIND_DEBUG") == "1"
        while not self._should_stop.is_set():
            if tab.pane_id is None:
                _dlog("_watch_pane exiting pane_id=None tab_id=" + tab.id)
                return

            dead = tmux_utils.pane_is_dead(tab.pane_id)
            _dlog(
                "_watch_pane poll tab_id="
                + tab.id
                + " pane_id="
                + str(tab.pane_id)
                + " dead="
                + str(dead)
            )
            if debug_enabled:
                pane_pid = tmux_utils.pane_pid(tab.pane_id)
                pane_cmd = tmux_utils.pane_current_command(tab.pane_id)
                _dlog(
                    "_watch_pane status tab_id="
                    + tab.id
                    + " pane_id="
                    + str(tab.pane_id)
                    + " pane_pid="
                    + str(pane_pid)
                    + " pane_current_command="
                    + str(pane_cmd)
                )
            if dead:
                _dlog("_watch_pane detected dead pane pane_id=" + str(tab.pane_id) + " tab_id=" + tab.id)
                await self._close_dead_pane_tab(tab)
                return

            # Poll fairly frequently so the sidebar updates quickly after `pi` quits.
            await asyncio.sleep(0.2)

    async def _close_dead_pane_tab(self, tab: Tab) -> None:
        # Remove tab from sidebar state.
        _dlog("_close_dead_pane_tab enter tab_id=" + tab.id + " pane_id=" + str(tab.pane_id))
        async with self._lock:
            if tab not in self.tabs:
                _dlog("_close_dead_pane_tab tab already removed tab_id=" + tab.id)
                return
            idx = self.tabs.index(tab)
            self.tabs.pop(idx)
            _dlog(
                "_close_dead_pane_tab removed tab_id="
                + tab.id
                + " remaining_tabs="
                + str(len(self.tabs))
            )

        # Adjust active index.
        if not self.tabs:
            need_new_tab = True
        else:
            need_new_tab = False
            if idx < self.active_index:
                self.active_index -= 1
            if self.active_index >= len(self.tabs):
                self.active_index = len(self.tabs) - 1

        # Stop tab processes outside the lock.
        self._apply_profile_audio(tab, "delete")
        tab.pane_id = None
        tab.pane_task = None
        await self._stop_tab(tab)

        if need_new_tab:
            # If there are no remaining tabs, stay empty.
            await self._sync_music()
            await self._broadcast_state()
            return

        active = self.active_tab() if self.tabs else None
        if active and active.pane_id is not None:
            self._select_pane_as_visible(active.pane_id)
        await self._sync_music()
        await self._broadcast_state()

    async def _handle_event(self, tab: Tab, event: dict) -> None:
        tab.last_event_at = now_ts()
        event_type = event.get("type")
        summary = self._summarize_event(str(event_type or "event"), event)
        if event_type == "session":
            tab.session_id = event.get("id")
            tab.session_file = event.get("sessionFile")
            # Pi can emit a (re)session event more than once.
            # Treat it as initialization unless the tab is already actively running.
            if tab.state in {"new", "idle", "stale"}:
                tab.state = "idle"
        elif event_type == "agent_start":
            tab.state = "busy"
        elif event_type in {"tool_execution_start", "tool_execution_update", "tool_execution_end"}:
            tab.state = "tool"
        elif event_type == "queue_update":
            tab.state = "busy"
        elif event_type == "extension_ui_request":
            tab.state = "requesting_permissions"
            self._apply_profile_audio(tab, "permission_request")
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
        self._record_tab_event(tab, str(event_type or "event"), summary, count_unread=True, timestamp=tab.last_event_at)
        await self._broadcast_state()

    # No-op: interactive pi is started immediately when the pane is created.

    def _apply_profile_audio(self, tab: Tab, action: str) -> None:
        profile = self.config.profile(tab.profile)
        if not profile.sounds_enabled:
            return
        if action == "create":
            self.sound.play_sound(profile.create_sound, enabled=profile.sounds_enabled, volume=profile.sounds_volume)
        elif action == "select":
            self.sound.play_sound(profile.select_sound, enabled=profile.sounds_enabled, volume=profile.sounds_volume)
        elif action == "delete":
            self.sound.play_sound(profile.delete_sound, enabled=profile.sounds_enabled, volume=profile.sounds_volume)
        elif action == "finish":
            self.sound.play_sound(profile.finish_sound, enabled=profile.sounds_enabled, volume=profile.sounds_volume)
        elif action == "permission_request":
            self.sound.play_sound(
                profile.permission_request_sound,
                enabled=profile.sounds_enabled,
                volume=profile.sounds_volume,
            )

    async def prompt(self, text: str) -> None:
        tab = self.active_tab()
        if tab.pane_id is None:
            return
        tmux_utils.send_keys(tab.pane_id, text)
        tab.last_event_at = now_ts()
        await self._broadcast_state()

    def active_tab(self) -> Tab:
        return self.tabs[self.active_index]

    async def select_tab(self, index: int) -> None:
        if not self.tabs:
            return
        self.active_index = index % len(self.tabs)
        active = self.active_tab()
        active.last_event_at = now_ts()
        active.unread_count = 0
        self._apply_profile_audio(active, "select")
        await self._sync_music()
        if active.pane_id is not None:
            self._select_pane_as_visible(active.pane_id)
        await self._broadcast_state()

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
            await self._sync_music()
            await self._broadcast_state()
            return
        self.active_index = min(index, len(self.tabs) - 1)
        active = self.active_tab()
        active.last_event_at = now_ts()
        self._apply_profile_audio(active, "select")
        await self._sync_music()
        if active.pane_id is not None:
            self._select_pane_as_visible(active.pane_id)
        await self._broadcast_state()

    async def _stop_tab(self, tab: Tab) -> None:
        if tab.task is not None:
            tab.task.cancel()
            try:
                await tab.task
            except asyncio.CancelledError:
                pass
            except Exception:
                pass

        if tab.session_task is not None:
            tab.session_task.cancel()
            try:
                await tab.session_task
            except asyncio.CancelledError:
                pass
            except Exception:
                pass

        if tab.idle_debounce_task is not None:
            tab.idle_debounce_task.cancel()
            tab.idle_debounce_task = None

        if tab.rpc is not None:
            await tab.rpc.close()
            tab.rpc = None

        if tab.pane_task is not None:
            current = asyncio.current_task()
            if tab.pane_task is not current:
                tab.pane_task.cancel()
                try:
                    await tab.pane_task
                except asyncio.CancelledError:
                    pass
            tab.pane_task = None

        if tab.pane_id is not None:
            tmux_utils.kill_pane(tab.pane_id)
            tab.pane_id = None
        tab.interactive_started = False

    async def toggle_sidebar(self) -> None:
        self.sidebar_visible = not self.sidebar_visible
        await self._broadcast_state()

    async def toggle_music(self) -> None:
        self.config.music_enabled = not self.config.music_enabled
        await self._sync_music()
        await self._broadcast_state()

    async def set_music_enabled(self, enabled: bool) -> None:
        self.config.music_enabled = enabled
        await self._sync_music()
        await self._broadcast_state()

    async def set_music_volume(self, volume: int) -> None:
        self.config.music_volume = max(0, min(100, int(volume)))
        await self._sync_music()
        await self._broadcast_state()

    async def stop_music(self) -> None:
        self.sound.stop_music()
        await self._broadcast_state()

    async def set_sounds_enabled(self, enabled: bool) -> None:
        self._active_profile().sounds_enabled = enabled
        await self._broadcast_state()

    async def toggle_sounds(self) -> None:
        profile = self._active_profile()
        profile.sounds_enabled = not profile.sounds_enabled
        await self._broadcast_state()

    async def set_sounds_volume(self, volume: int) -> None:
        profile = self._active_profile()
        profile.sounds_volume = max(0, min(100, int(volume)))
        await self._broadcast_state()

    def snapshot(self) -> dict:
        active_profile = self._active_profile()
        tabs = [
            self._tab_snapshot(tab).__dict__
            for tab in self.tabs
        ]
        return {
            "sidebar_visible": self.sidebar_visible,
            "hint_overlay_started_at": self.hint_overlay_started_at,
            "hint_overlay_until": self.hint_overlay_until,
            "active_index": self.active_index,
            "sounds_enabled": active_profile.sounds_enabled,
            "sounds_volume": active_profile.sounds_volume,
            "music_enabled": self.config.music_enabled,
            "music_volume": self.config.music_volume,
            "music_active": self.sound.music_active,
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
            if command == "watch":
                return {"ok": True, "state": self.snapshot(), "stream": True}
            if command == "toggle":
                await self.toggle_sidebar()
                return {"ok": True, "state": self.snapshot()}
            if command == "hints":
                self.hint_overlay_started_at = now_ts()
                self.hint_overlay_until = self.hint_overlay_started_at + 8
                await self._broadcast_state()
                return {"ok": True, "state": self.snapshot()}
            if command == "shutdown":
                self._should_stop.set()
                return {"ok": True}
            if command == "next":
                try:
                    await self.next_tab()
                    return {"ok": True, "state": self.snapshot()}
                except Exception as exc:
                    return {"ok": False, "error": str(exc)}
            if command == "prev":
                try:
                    await self.prev_tab()
                    return {"ok": True, "state": self.snapshot()}
                except Exception as exc:
                    return {"ok": False, "error": str(exc)}
            if command == "select":
                try:
                    await self.select_tab(int(payload.get("index", 0)))
                    return {"ok": True, "state": self.snapshot()}
                except Exception as exc:
                    return {"ok": False, "error": str(exc)}
            if command == "new":
                try:
                    await self.new_tab(
                        payload.get("title"),
                        payload.get("profile"),
                        anchor_pane_id=payload.get("anchor_pane_id"),
                    )
                    return {"ok": True, "state": self.snapshot()}
                except Exception as exc:
                    return {"ok": False, "error": str(exc)}
            if command == "delete":
                try:
                    await self.delete_tab(payload.get("index"))
                    return {"ok": True, "state": self.snapshot()}
                except Exception as exc:
                    return {"ok": False, "error": str(exc)}
            if command == "prompt":
                try:
                    await self.prompt(str(payload.get("message", "")))
                    return {"ok": True}
                except Exception as exc:
                    return {"ok": False, "error": str(exc)}
            if command == "music-toggle":
                try:
                    await self.toggle_music()
                    return {"ok": True, "state": self.snapshot()}
                except Exception as exc:
                    return {"ok": False, "error": str(exc)}
            if command == "music-enable":
                try:
                    await self.set_music_enabled(True)
                    return {"ok": True, "state": self.snapshot()}
                except Exception as exc:
                    return {"ok": False, "error": str(exc)}
            if command == "music-disable":
                try:
                    await self.set_music_enabled(False)
                    return {"ok": True, "state": self.snapshot()}
                except Exception as exc:
                    return {"ok": False, "error": str(exc)}
            if command == "music-volume":
                try:
                    await self.set_music_volume(int(payload.get("volume", 100)))
                    return {"ok": True, "state": self.snapshot()}
                except Exception as exc:
                    return {"ok": False, "error": str(exc)}
            if command == "music-stop":
                try:
                    await self.stop_music()
                    return {"ok": True, "state": self.snapshot()}
                except Exception as exc:
                    return {"ok": False, "error": str(exc)}
            if command == "sounds-toggle":
                try:
                    await self.toggle_sounds()
                    return {"ok": True, "state": self.snapshot()}
                except Exception as exc:
                    return {"ok": False, "error": str(exc)}
            if command == "sounds-enable":
                try:
                    await self.set_sounds_enabled(True)
                    return {"ok": True, "state": self.snapshot()}
                except Exception as exc:
                    return {"ok": False, "error": str(exc)}
            if command == "sounds-disable":
                try:
                    await self.set_sounds_enabled(False)
                    return {"ok": True, "state": self.snapshot()}
                except Exception as exc:
                    return {"ok": False, "error": str(exc)}
            if command == "sounds-volume":
                try:
                    await self.set_sounds_volume(int(payload.get("volume", 100)))
                    return {"ok": True, "state": self.snapshot()}
                except Exception as exc:
                    return {"ok": False, "error": str(exc)}
            return {"ok": False, "error": f"unknown command: {command}"}

    async def _handle_client(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        subscribed = False
        try:
            while True:
                line = await reader.readline()
                if not line:
                    break
                request = json.loads(line.decode("utf-8"))
                response = await self.handle_command(request.get("command", ""), request.get("payload"))
                writer.write((json.dumps(response) + "\n").encode("utf-8"))
                await writer.drain()
                if response.get("stream"):
                    self._watchers.add(writer)
                    subscribed = True
                    await reader.read()
                    break
        finally:
            if subscribed:
                self._watchers.discard(writer)
            writer.close()
            await writer.wait_closed()


async def daemon_main(config: AppConfig) -> None:
    daemon = HiveMindDaemon(config)
    await daemon.start()
