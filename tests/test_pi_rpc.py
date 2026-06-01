from __future__ import annotations

from pathlib import Path
import tempfile
import unittest
from unittest.mock import AsyncMock, patch

from hivemind.pi_rpc import PiRpcProcess


class PiRpcTests(unittest.IsolatedAsyncioTestCase):
    async def test_start_defaults_to_global_pi_config_dir(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            session_dir = root / "session"
            process = object()

            with patch("hivemind.pi_rpc.asyncio.create_subprocess_shell", new=AsyncMock(return_value=process)) as create_proc:
                rpc = PiRpcProcess(session_dir=session_dir, cwd=root)
                await rpc.start()

            self.assertIs(rpc.process, process)
            self.assertEqual(
                create_proc.call_args.kwargs["env"]["PI_CODING_AGENT_DIR"],
                str(Path.home() / ".pi" / "agent"),
            )


if __name__ == "__main__":
    unittest.main()
