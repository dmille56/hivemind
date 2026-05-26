import asyncio
import contextlib
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch, AsyncMock

from hivemind.config import AppConfig, ProfileConfig
from hivemind.daemon import HiveMindDaemon


class DaemonTests(unittest.IsolatedAsyncioTestCase):
    async def test_new_tab_and_snapshot(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            config = AppConfig(
                root_dir=root,
                state_dir=root / ".hivemind",
                socket_path=root / ".hivemind" / "socket",
                pi_config_dir=root / ".pi-agent",
                profiles={"default": ProfileConfig(name="default")},
            )
            daemon = HiveMindDaemon(config)

            session_root = config.state_dir / "sessions"
            await daemon.new_tab(spawn_process=False)
            snapshot = daemon.snapshot()
            self.assertEqual(len(snapshot["tabs"]), 1)
            self.assertEqual(snapshot["active_index"], 0)

    def test_daemon_warns_on_missing_audio_assets(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            create_sound = root / "create.mp3"
            create_sound.write_bytes(b"fake")
            config = AppConfig(
                root_dir=root,
                state_dir=root / ".hivemind",
                socket_path=root / ".hivemind" / "socket",
                pi_config_dir=root / ".pi-agent",
                music_path=root / "missing.mp3",
                profiles={
                    "default": ProfileConfig(
                        name="default",
                        create_sound=create_sound,
                    )
                },
            )

            stderr = io.StringIO()
            with contextlib.redirect_stderr(stderr):
                HiveMindDaemon(config)

            warning = stderr.getvalue()
            self.assertIn("warning: missing audio assets", warning)
            self.assertIn("missing.mp3", warning)

    async def test_new_tab_spawns_agent_pane(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            config = AppConfig(
                root_dir=root,
                state_dir=root / ".hivemind",
                socket_path=root / ".hivemind" / "socket",
                pi_config_dir=root / ".pi-agent",
                profiles={"default": ProfileConfig(name="default")},
            )
            daemon = HiveMindDaemon(config)

            session_root = config.state_dir / "sessions"

            def fake_split_agent_pane(*args, **kwargs):
                # The daemon will create the session dir before calling split.
                # Create a dummy jsonl file so the daemon doesn't wait.
                self.last_split_command = kwargs.get("command")
                session_dirs = [p for p in session_root.glob("*") if p.is_dir()]
                if session_dirs:
                    latest = max(session_dirs, key=lambda p: p.stat().st_mtime)
                    (latest / "dummy.jsonl").write_text("{}\n", encoding="utf-8")
                return 0, "%%1", None

            with patch(
                "hivemind.daemon.tmux_utils.split_agent_pane",
                side_effect=fake_split_agent_pane,
            ) as split, patch(
                "hivemind.daemon.tmux_utils.ensure_parking_anchor_pane",
                return_value="%parking",
            ) as ensure_parking, patch(
                "hivemind.daemon.tmux_utils.select_pane",
                return_value=0,
            ), patch(
                "hivemind.daemon.HiveMindDaemon._watch_session_jsonl",
                new=AsyncMock(return_value=None),
            ), patch(
                "hivemind.daemon.HiveMindDaemon._watch_pane",
                new=AsyncMock(return_value=None),
            ):
                tab = await daemon.new_tab(anchor_pane_id="%anchor")
                self.assertEqual(tab.pane_id, "%%1")
                self.assertEqual(split.call_args.kwargs.get("from_pane_id"), "%parking")
                ensure_parking.assert_called_once()
                self.assertEqual(ensure_parking.call_args.kwargs.get("anchor_pane_id"), "%anchor")

                # Command wrapper should allow the tmux pane to exit after `pi` returns.
                cmd = self.last_split_command
                self.assertEqual(cmd[:2], ["bash", "-lc"])
                self.assertIn("env PI_CODING_AGENT_DIR=", cmd[2])
                self.assertIn("rc=$?; exit $rc", cmd[2])

    async def test_new_tab_recreates_dead_cached_parking_anchor(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            config = AppConfig(
                root_dir=root,
                state_dir=root / ".hivemind",
                socket_path=root / ".hivemind" / "socket",
                pi_config_dir=root / ".pi-agent",
                profiles={"default": ProfileConfig(name="default")},
            )
            daemon = HiveMindDaemon(config)
            daemon.agents_anchor_pane_id = "%dead"

            with patch("hivemind.daemon.tmux_utils.pane_exists", return_value=True), patch(
                "hivemind.daemon.tmux_utils.pane_is_dead", return_value=True
            ) as pane_is_dead, patch(
                "hivemind.daemon.tmux_utils.ensure_parking_anchor_pane",
                return_value="%parking-new",
            ) as ensure_parking, patch(
                "hivemind.daemon.tmux_utils.split_agent_pane",
                return_value=(0, "%1", None),
            ), patch(
                "hivemind.daemon.tmux_utils.select_pane",
                return_value=0,
            ), patch(
                "hivemind.daemon.HiveMindDaemon._watch_session_jsonl",
                new=AsyncMock(return_value=None),
            ), patch(
                "hivemind.daemon.HiveMindDaemon._watch_pane",
                new=AsyncMock(return_value=None),
            ):
                tab = await daemon.new_tab(anchor_pane_id="%anchor")

            self.assertEqual(tab.pane_id, "%1")
            pane_is_dead.assert_called_once_with("%dead")
            ensure_parking.assert_called_once_with(anchor_pane_id="%anchor")
            self.assertEqual(daemon.agents_anchor_pane_id, "%parking-new")

    async def test_new_tab_rolls_back_on_split_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            config = AppConfig(
                root_dir=root,
                state_dir=root / ".hivemind",
                socket_path=root / ".hivemind" / "socket",
                pi_config_dir=root / ".pi-agent",
                profiles={"default": ProfileConfig(name="default")},
            )
            daemon = HiveMindDaemon(config)

            def fake_split_agent_pane(*args, **kwargs):
                return 1, None, "tmux:split-window failed"

            with patch(
                "hivemind.daemon.tmux_utils.split_agent_pane",
                side_effect=fake_split_agent_pane,
            ), patch(
                "hivemind.daemon.tmux_utils.ensure_parking_anchor_pane",
                return_value="%parking",
            ), patch(
                "hivemind.daemon.tmux_utils.select_pane",
                return_value=0,
            ):
                with self.assertRaises(RuntimeError):
                    await daemon.new_tab(anchor_pane_id="%anchor")

            # The tab should not remain after pane creation fails.
            self.assertEqual(len(daemon.tabs), 0)

    async def test_snapshot_includes_tab_metadata(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            config = AppConfig(
                root_dir=root,
                state_dir=root / ".hivemind",
                socket_path=root / ".hivemind" / "socket",
                pi_config_dir=root / ".pi-agent",
                profiles={"default": ProfileConfig(name="default", model="gpt-5.4-nano", provider="openai")},
            )
            daemon = HiveMindDaemon(config)
            tab = await daemon.new_tab(spawn_process=False)
            tab.session_file = "/tmp/session/foo.jsonl"
            snapshot = daemon.snapshot()
            tab_state = snapshot["tabs"][0]
            self.assertEqual(tab_state["model"], "gpt-5.4-nano")
            self.assertEqual(tab_state["provider"], "openai")
            self.assertEqual(tab_state["session_name"], "foo.jsonl")

    async def test_event_history_records_unread_activity(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            config = AppConfig(
                root_dir=root,
                state_dir=root / ".hivemind",
                socket_path=root / ".hivemind" / "socket",
                pi_config_dir=root / ".pi-agent",
                profiles={"default": ProfileConfig(name="default")},
            )
            daemon = HiveMindDaemon(config)

            await daemon.new_tab(spawn_process=False, title="active")
            await daemon.new_tab(spawn_process=False, title="background")
            daemon.active_index = 0
            background = daemon.tabs[1]

            await daemon._handle_event(background, {"type": "agent_start"})
            await daemon._handle_event(background, {"type": "tool_execution_end", "tool": "search"})

            snapshot = daemon.snapshot()
            tab_state = snapshot["tabs"][1]
            self.assertEqual(tab_state["unread_count"], 2)
            self.assertEqual([event["summary"] for event in tab_state["recent_events"]], [
                "Agent started",
                "Tool finished: search",
            ])

            await daemon.select_tab(1)
            self.assertEqual(daemon.tabs[1].unread_count, 0)

    async def test_event_history_is_bounded(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            config = AppConfig(
                root_dir=root,
                state_dir=root / ".hivemind",
                socket_path=root / ".hivemind" / "socket",
                pi_config_dir=root / ".pi-agent",
                profiles={"default": ProfileConfig(name="default")},
            )
            daemon = HiveMindDaemon(config)
            tab = await daemon.new_tab(spawn_process=False, title="t0")

            for _ in range(10):
                await daemon._handle_event(tab, {"type": "queue_update"})

            self.assertEqual(len(tab.recent_events), 8)
            self.assertEqual(tab.recent_events[-1]["summary"], "Queue updated")

    async def test_select_tab_does_not_override_active_state(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            config = AppConfig(
                root_dir=root,
                state_dir=root / ".hivemind",
                socket_path=root / ".hivemind" / "socket",
                pi_config_dir=root / ".pi-agent",
                profiles={"default": ProfileConfig(name="default")},
            )
            daemon = HiveMindDaemon(config)

            tab0 = await daemon.new_tab(spawn_process=False, title="t0")
            tab1 = await daemon.new_tab(spawn_process=False, title="t1")

            tab0.state = "busy"
            self.assertEqual(daemon.active_index, 1)

            # Selecting the busy tab should not force it back to idle.
            await daemon.select_tab(0)
            self.assertEqual(daemon.tabs[0].state, "busy")

    async def test_select_tab_swaps_into_visible_slot_when_sidebar_open(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            config = AppConfig(
                root_dir=root,
                state_dir=root / ".hivemind",
                socket_path=root / ".hivemind" / "socket",
                pi_config_dir=root / ".pi-agent",
                profiles={"default": ProfileConfig(name="default", sounds_enabled=False)},
                music_enabled=False,
            )
            daemon = HiveMindDaemon(config)

            # Two background panes (in parking). Selection should swap the active pane
            # into the content slot.
            tab0 = await daemon.new_tab(spawn_process=False, title="t0")
            tab1 = await daemon.new_tab(spawn_process=False, title="t1")
            tab0.pane_id = "%tab0"
            tab1.pane_id = "%tab1"

            with patch(
                "hivemind.daemon.tmux_utils.read_sidebar_pane_id",
                return_value="%sidebar",
            ), patch(
                "hivemind.daemon.tmux_utils.read_content_pane_id",
                return_value="%content",
            ), patch(
                "hivemind.daemon.tmux_utils.pane_window_id",
                side_effect=lambda pane_id: "%win1" if pane_id in {"%sidebar", "%content"} else None,
            ), patch(
                "hivemind.daemon.tmux_utils.infer_content_pane_id_from_sidebar",
                return_value=None,
            ), patch(
                "hivemind.daemon.tmux_utils.create_content_placeholder_pane",
                return_value="%placeholder",
            ), patch(
                "hivemind.daemon.tmux_utils.swap_panes",
                return_value=0,
            ) as swap, patch(
                "hivemind.daemon.tmux_utils.write_content_pane_id",
            ) as write_content, patch(
                "hivemind.daemon.tmux_utils.select_pane",
                return_value=0,
            ):
                await daemon.select_tab(1)

            swap.assert_called_once_with("%content", "%tab1")
            write_content.assert_not_called()

    async def test_select_tab_recreates_placeholder_when_content_slot_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            config = AppConfig(
                root_dir=root,
                state_dir=root / ".hivemind",
                socket_path=root / ".hivemind" / "socket",
                pi_config_dir=root / ".pi-agent",
                profiles={"default": ProfileConfig(name="default", sounds_enabled=False)},
                music_enabled=False,
            )
            daemon = HiveMindDaemon(config)

            tab0 = await daemon.new_tab(spawn_process=False, title="t0")
            tab1 = await daemon.new_tab(spawn_process=False, title="t1")
            tab0.pane_id = "%tab0"
            tab1.pane_id = "%tab1"

            with patch(
                "hivemind.daemon.tmux_utils.read_sidebar_pane_id",
                return_value="%sidebar",
            ), patch(
                "hivemind.daemon.tmux_utils.read_content_pane_id",
                return_value=None,
            ), patch(
                "hivemind.daemon.tmux_utils.pane_window_id",
                side_effect=lambda pane_id: "%win1" if pane_id == "%sidebar" else None,
            ), patch(
                "hivemind.daemon.tmux_utils.infer_content_pane_id_from_sidebar",
                return_value=None,
            ), patch(
                "hivemind.daemon.tmux_utils.create_content_placeholder_pane",
                return_value="%placeholder",
            ), patch(
                "hivemind.daemon.tmux_utils.swap_panes",
                return_value=0,
            ) as swap, patch(
                "hivemind.daemon.tmux_utils.write_content_pane_id",
            ), patch(
                "hivemind.daemon.tmux_utils.select_pane",
                return_value=0,
            ):
                await daemon.select_tab(1)

            swap.assert_called_once_with("%placeholder", "%tab1")

    async def test_select_tab_rediscover_sidebar_when_sidebar_file_stale(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            config = AppConfig(
                root_dir=root,
                state_dir=root / ".hivemind",
                socket_path=root / ".hivemind" / "socket",
                pi_config_dir=root / ".pi-agent",
                profiles={"default": ProfileConfig(name="default", sounds_enabled=False)},
                music_enabled=False,
            )
            daemon = HiveMindDaemon(config)

            tab0 = await daemon.new_tab(spawn_process=False, title="t0")
            tab1 = await daemon.new_tab(spawn_process=False, title="t1")
            tab0.pane_id = "%tab0"
            tab1.pane_id = "%tab1"

            with patch(
                "hivemind.daemon.tmux_utils.read_sidebar_pane_id",
                return_value=None,
            ), patch(
                "hivemind.daemon.tmux_utils.discover_pane_id_by_title",
                return_value="%sidebar",
            ) as discover, patch(
                "hivemind.daemon.tmux_utils.toggle_sidebar_pane",
                return_value=0,
            ) as toggle, patch(
                "hivemind.daemon.tmux_utils.read_content_pane_id",
                return_value="%content",
            ), patch(
                "hivemind.daemon.tmux_utils.pane_window_id",
                side_effect=lambda pane_id: "%win1" if pane_id in {"%sidebar", "%content"} else None,
            ), patch(
                "hivemind.daemon.tmux_utils.infer_content_pane_id_from_sidebar",
                return_value=None,
            ), patch(
                "hivemind.daemon.tmux_utils.create_content_placeholder_pane",
                return_value="%placeholder",
            ), patch(
                "hivemind.daemon.tmux_utils.swap_panes",
                return_value=0,
            ) as swap, patch(
                "hivemind.daemon.tmux_utils.write_content_pane_id",
            ), patch(
                "hivemind.daemon.tmux_utils.select_pane",
                return_value=0,
            ):
                await daemon.select_tab(1)

            discover.assert_called_once()
            toggle.assert_not_called()
            self.assertEqual((config.state_dir / "sidebar.pane").read_text(encoding="utf-8").strip(), "%sidebar")
            swap.assert_called_once_with("%content", "%tab1")

    async def test_select_tab_rebuilds_content_when_tracked_pane_is_in_other_window(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            config = AppConfig(
                root_dir=root,
                state_dir=root / ".hivemind",
                socket_path=root / ".hivemind" / "socket",
                pi_config_dir=root / ".pi-agent",
                profiles={"default": ProfileConfig(name="default", sounds_enabled=False)},
                music_enabled=False,
            )
            daemon = HiveMindDaemon(config)

            tab0 = await daemon.new_tab(spawn_process=False, title="t0")
            tab1 = await daemon.new_tab(spawn_process=False, title="t1")
            tab0.pane_id = "%tab0"
            tab1.pane_id = "%tab1"

            with patch(
                "hivemind.daemon.tmux_utils.read_sidebar_pane_id",
                return_value="%sidebar",
            ), patch(
                "hivemind.daemon.tmux_utils.read_content_pane_id",
                return_value="%otherwindowpane",
            ), patch(
                "hivemind.daemon.tmux_utils.pane_window_id",
                side_effect=lambda pane_id: "%sidebarwin" if pane_id == "%sidebar" else "%otherwin",
            ), patch(
                "hivemind.daemon.tmux_utils.infer_content_pane_id_from_sidebar",
                return_value=None,
            ), patch(
                "hivemind.daemon.tmux_utils.create_content_placeholder_pane",
                return_value="%placeholder",
            ) as create_placeholder, patch(
                "hivemind.daemon.tmux_utils.write_content_pane_id",
            ) as write_content, patch(
                "hivemind.daemon.tmux_utils.swap_panes",
                return_value=0,
            ) as swap, patch(
                "hivemind.daemon.tmux_utils.select_pane",
                return_value=0,
            ):
                await daemon.select_tab(1)

            create_placeholder.assert_called_once_with("%sidebar", config.sidebar_width)
            write_content.assert_called_once_with(config.state_dir, "%placeholder")
            swap.assert_called_once_with("%placeholder", "%tab1")

    async def test_session_entry_does_not_clobber_busy(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            config = AppConfig(
                root_dir=root,
                state_dir=root / ".hivemind",
                socket_path=root / ".hivemind" / "socket",
                pi_config_dir=root / ".pi-agent",
                profiles={"default": ProfileConfig(name="default")},
            )
            daemon = HiveMindDaemon(config)
            tab = await daemon.new_tab(spawn_process=False, title="t0")

            tab.state = "busy"

            daemon._apply_session_jsonl_entry(
                tab,
                {
                    "type": "session",
                    "id": "sess-1",
                    "version": 3,
                    "timestamp": "2024-12-03T14:00:00.000Z",
                    "cwd": "/tmp/project",
                },
            )

            self.assertEqual(tab.state, "busy")

    async def test_extension_permission_request_plays_sound(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            permission_sound = root / "permission_request.wav"
            permission_sound.write_bytes(b"fake")
            config = AppConfig(
                root_dir=root,
                state_dir=root / ".hivemind",
                socket_path=root / ".hivemind" / "socket",
                pi_config_dir=root / ".pi-agent",
                profiles={
                    "default": ProfileConfig(
                        name="default",
                        permission_request_sound=permission_sound,
                    )
                },
            )
            daemon = HiveMindDaemon(config)
            tab = await daemon.new_tab(spawn_process=False, title="t0")

            with patch.object(daemon.sound, "play_sound") as play_sound:
                await daemon._handle_event(tab, {"type": "extension_ui_request", "reason": "tool approval"})

            play_sound.assert_called_once_with(permission_sound, enabled=True, volume=100)
            self.assertEqual(tab.state, "requesting_permissions")


if __name__ == "__main__":
    unittest.main()
