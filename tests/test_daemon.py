import asyncio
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

            class FakeRpc:
                def __init__(self, *args, **kwargs):
                    pass

                async def start(self):
                    return None

                async def events(self):
                    if False:
                        yield {}

                async def close(self):
                    return None

            def fake_split_agent_pane(*args, **kwargs):
                # The daemon will create the session dir before calling split.
                # Create a dummy jsonl file so the daemon doesn't wait.
                session_dirs = [p for p in session_root.glob("*") if p.is_dir()]
                if session_dirs:
                    latest = max(session_dirs, key=lambda p: p.stat().st_mtime)
                    (latest / "dummy.jsonl").write_text("{}\n", encoding="utf-8")
                return 0, "%%1"

            with patch(
                "hivemind.daemon.PiRpcProcess",
                side_effect=lambda *args, **kwargs: FakeRpc(),
            ) as rpc_ctor, patch(
                "hivemind.daemon.tmux_utils.split_agent_pane",
                side_effect=fake_split_agent_pane,
            ) as split, patch(
                "hivemind.daemon.tmux_utils.select_pane",
                return_value=0,
            ), patch(
                "hivemind.daemon.HiveMindDaemon._watch_tab",
                new=AsyncMock(return_value=None),
            ), patch(
                "hivemind.daemon.HiveMindDaemon._watch_pane",
                new=AsyncMock(return_value=None),
            ):
                tab = await daemon.new_tab(anchor_pane_id="%anchor")
                self.assertEqual(tab.pane_id, "%%1")
                self.assertEqual(split.call_args.kwargs.get("from_pane_id"), "%anchor")
                self.assertTrue(rpc_ctor.called)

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


if __name__ == "__main__":
    unittest.main()
