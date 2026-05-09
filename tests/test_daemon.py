import asyncio
from pathlib import Path
import tempfile
import unittest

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


if __name__ == "__main__":
    unittest.main()
