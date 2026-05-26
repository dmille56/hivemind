from pathlib import Path
import io
import tempfile
import unittest
from unittest import mock

from hivemind.cli import _cleanup_stale_daemon_lock, _daemon_debug_state, _daemon_lock_is_live, _write_daemon_lock, main
from hivemind.config import AppConfig, ProfileConfig
from hivemind.proctitle import set_process_title
from hivemind.sidebar import _ch, _sidebar_key_action


class CliTests(unittest.TestCase):
    def test_daemon_lock_helpers(self):
        with tempfile.TemporaryDirectory() as tmp:
            lock_path = Path(tmp) / "daemon.lock"
            self.assertTrue(_write_daemon_lock(lock_path))
            self.assertTrue(_daemon_lock_is_live(lock_path))
            lock_path.write_text('{"pid": 999999, "started_at": 0}', encoding="utf-8")
            _cleanup_stale_daemon_lock(lock_path)
            self.assertFalse(lock_path.exists())

    def test_daemon_debug_state(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            config = AppConfig(
                root_dir=root,
                state_dir=root / ".hivemind",
                socket_path=root / ".hivemind" / "socket",
                pi_config_dir=root / ".pi-agent",
                profiles={"default": ProfileConfig(name="default")},
            )
            state = _daemon_debug_state(config)
            self.assertEqual(state["root_dir"], str(root))
            self.assertFalse(state["socket_live"])
            self.assertFalse(state["lock_live"])

    def test_set_process_title_does_not_error(self):
        set_process_title("hivemind-test")

    def test_sidebar_acs_fallbacks_to_ascii(self):
        with mock.patch("hivemind.sidebar.curses.ACS_ULCORNER", 0x110000, create=True):
            self.assertEqual(_ch("ACS_ULCORNER", "+"), "+")

    def test_sidebar_acs_byte_value_is_decoded(self):
        with mock.patch("hivemind.sidebar.curses.ACS_ULCORNER", ord("q"), create=True):
            self.assertEqual(_ch("ACS_ULCORNER", "+"), "q")

    def test_sidebar_key_actions_include_tab_switching(self):
        self.assertEqual(_sidebar_key_action(ord(",")), (",", "prev", None, False))
        self.assertEqual(_sidebar_key_action(ord(".")), (".", "next", None, False))
        self.assertEqual(_sidebar_key_action(ord("1")), ("1", "select", {"index": 0}, False))
        self.assertEqual(_sidebar_key_action(ord("9")), ("9", "select", {"index": 8}, False))

    def test_ctl_new_is_silent(self):
        with mock.patch("hivemind.cli._send_command", return_value={"ok": True, "state": {}}), mock.patch(
            "sys.stdout", new_callable=io.StringIO
        ) as stdout:
            self.assertEqual(main(["ctl", "new"]), 0)
            self.assertEqual(stdout.getvalue(), "")

    def test_ctl_state_prints_json(self):
        with mock.patch("hivemind.cli._send_command", return_value={"ok": True, "state": {}}), mock.patch(
            "sys.stdout", new_callable=io.StringIO
        ) as stdout:
            self.assertEqual(main(["ctl", "state"]), 0)
            self.assertIn('"ok": true', stdout.getvalue())

    def test_ctl_audio_controls_are_supported(self):
        with mock.patch("hivemind.cli._send_command", return_value={"ok": True, "state": {}}):
            self.assertEqual(main(["ctl", "music-toggle"]), 0)
            self.assertEqual(main(["ctl", "music-volume", "80"]), 0)
            self.assertEqual(main(["ctl", "sounds-toggle"]), 0)
            self.assertEqual(main(["ctl", "sounds-volume", "80"]), 0)

    def test_sidebar_command_passes_runtime_config(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            config = AppConfig(
                root_dir=root,
                state_dir=root / ".hivemind",
                socket_path=root / ".hivemind" / "socket",
                pi_config_dir=root / ".pi-agent",
                profiles={"default": ProfileConfig(name="default")},
            )
            with mock.patch("hivemind.cli._load_config_scoped_to_tmux_session", return_value=config), mock.patch(
                "hivemind.cli._ensure_daemon_detached"
            ), mock.patch("hivemind.cli.run_sidebar") as run_sidebar:
                self.assertEqual(main(["sidebar"]), 0)
                run_sidebar.assert_called_once_with(config)


if __name__ == "__main__":
    unittest.main()
