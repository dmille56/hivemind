from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest import mock

import hivemind.tmux as tmux


class TmuxTests(unittest.TestCase):
    def test_generated_tmux_config_expands_session_and_pane_tokens(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "hivemind.tmux"
            tmux.write_tmux_config(path)
            text = path.read_text(encoding="utf-8")

        self.assertIn("run-shell -b", text)
        self.assertNotIn("HM_TMUX_SESSION_ID", text)
        self.assertNotIn("HM_TMUX_ANCHOR_PANE_ID", text)

    def test_toggle_closes_tracked_pane(self):
        with tempfile.TemporaryDirectory() as tmp:
            state_dir = Path(tmp)
            (state_dir / "sidebar.pane").write_text("%12\n", encoding="utf-8")

            def fake_tmux(*args: str) -> subprocess.CompletedProcess[str]:
                if args[0] == "display-message":
                    # #{pane_id} and #{session_id} are both queried.
                    if args[-1] == "#{pane_id}":
                        return subprocess.CompletedProcess(args, 0, stdout="%12\n", stderr="")
                    if args[-1] == "#{session_id}":
                        return subprocess.CompletedProcess(args, 0, stdout="S1\n", stderr="")
                    return subprocess.CompletedProcess(args, 0, stdout="", stderr="")
                if args[0] == "kill-pane":
                    return subprocess.CompletedProcess(args, 0, stdout="", stderr="")
                self.fail(f"unexpected tmux call: {args}")

            with mock.patch.object(tmux, "which", return_value="tmux"), mock.patch.object(tmux, "_tmux", side_effect=fake_tmux):
                self.assertEqual(tmux.toggle_sidebar_pane(state_dir=state_dir), 0)

            self.assertFalse((state_dir / "sidebar.pane").exists())

    def test_toggle_opens_and_tracks_new_pane(self):
        with tempfile.TemporaryDirectory() as tmp:
            state_dir = Path(tmp)
            split_args = {}

            def fake_tmux(*args: str) -> subprocess.CompletedProcess[str]:
                if args[0] == "list-panes":
                    return subprocess.CompletedProcess(args, 0, stdout="", stderr="")
                if args[0] == "display-message":
                    # current_pane_id() and current_session_id() are both queried.
                    if args[-1] == "#{pane_id}":
                        return subprocess.CompletedProcess(args, 0, stdout="%content\n", stderr="")
                    if args[-1] == "#{session_id}":
                        return subprocess.CompletedProcess(args, 0, stdout="S1\n", stderr="")
                    return subprocess.CompletedProcess(args, 0, stdout="", stderr="")
                if args[0] == "split-window":
                    split_args["args"] = args
                    return subprocess.CompletedProcess(args, 0, stdout="%99\n", stderr="")
                if args[0] == "select-pane":
                    # Can be called twice: once for sidebar, once for content.
                    if ("HiveMind sidebar" in args) or ("HiveMind content" in args) or (len(args) == 3 and args[1] == "-t"):
                        pass
                    else:
                        self.fail(f"unexpected select-pane args: {args}")
                    return subprocess.CompletedProcess(args, 0, stdout="", stderr="")
                self.fail(f"unexpected tmux call: {args}")

            with mock.patch.object(tmux, "which", return_value="tmux"), mock.patch.object(tmux, "_tmux", side_effect=fake_tmux):
                self.assertEqual(tmux.toggle_sidebar_pane(state_dir=state_dir), 0)

            self.assertEqual((state_dir / "sidebar.pane").read_text(encoding="utf-8").strip(), "%99")
            self.assertEqual((state_dir / "content.pane").read_text(encoding="utf-8").strip(), "%content")
            self.assertIn("sh -lc", split_args["args"][-1])
            self.assertIn("sidebar", split_args["args"][-1])

    def test_pane_is_dead_when_pid_and_command_missing(self):
        with mock.patch.object(tmux, "pane_dead", return_value=False), mock.patch.object(
            tmux, "pane_pid", return_value=None
        ), mock.patch.object(tmux, "pane_current_command", return_value=None):
            self.assertTrue(tmux.pane_is_dead("%1"))

    def test_pane_is_not_dead_when_pid_missing_but_command_present(self):
        with mock.patch.object(tmux, "pane_dead", return_value=False), mock.patch.object(
            tmux, "pane_pid", return_value=None
        ), mock.patch.object(tmux, "pane_current_command", return_value="bash"):
            self.assertFalse(tmux.pane_is_dead("%1"))

    def test_discover_pane_by_title_searches_server_wide(self):
        def fake_tmux(*args: str) -> subprocess.CompletedProcess[str]:
            if args[0] == "list-panes":
                return subprocess.CompletedProcess(
                    args,
                    0,
                    stdout="%1 other S0\n%2 HiveMind sidebar S1\n%3 HiveMind content S1\n",
                    stderr="",
                )
            self.fail(f"unexpected tmux call: {args}")

        with mock.patch.object(tmux, "which", return_value="tmux"), mock.patch.object(tmux, "_tmux", side_effect=fake_tmux):
            self.assertEqual(tmux.discover_pane_id_by_title("HiveMind sidebar"), "%2")


if __name__ == "__main__":
    unittest.main()
