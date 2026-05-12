import asyncio
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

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
            await daemon.new_tab(spawn_process=False)
            snapshot = daemon.snapshot()
            self.assertEqual(len(snapshot["tabs"]), 1)
            self.assertEqual(snapshot["active_index"], 0)

    async def test_new_tab_names_worker_process(self):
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

            class FakeProcess:
                stdin = None
                stdout = None
                returncode = 0

            with patch("hivemind.pi_rpc.asyncio.create_subprocess_shell", return_value=FakeProcess()) as create_shell:
                await daemon.new_tab()
                command = create_shell.call_args.args[0]
                self.assertIn("exec -a hivemind-worker:", command)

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
