from __future__ import annotations

from pathlib import Path
import curses
import stat
import sys
import tempfile
import textwrap
import time
import unittest
from types import SimpleNamespace
from unittest import mock

from hivemind.config import AppConfig, ProfileConfig
from hivemind.embedded_terminal import EmbeddedTerminal, build_milli_play_command, resolve_milli_binary


class FakeWindow:
    def __init__(self, rows: int, cols: int):
        self.rows = rows
        self.cols = cols
        self.cells: dict[tuple[int, int], tuple[str, int]] = {}

    def getmaxyx(self):
        return self.rows, self.cols

    def erase(self):
        self.cells.clear()

    def addstr(self, y: int, x: int, text: str, attr: int = 0):
        for offset, char in enumerate(text):
            self.cells[(y, x + offset)] = (char, attr)


def _wait_for(predicate, timeout: float = 3.0) -> None:
    deadline = time.monotonic() + timeout
    last_error: Exception | None = None
    while time.monotonic() < deadline:
        try:
            if predicate():
                return
        except Exception as exc:  # pragma: no cover - diagnostic path.
            last_error = exc
        time.sleep(0.05)
    if last_error is not None:
        raise AssertionError(str(last_error))
    raise AssertionError("timed out waiting for condition")


class EmbeddedTerminalTests(unittest.TestCase):
    def _config(self, root: Path, asset_name: str = "default.milli") -> AppConfig:
        asset_path = root / asset_name
        asset_path.write_text("placeholder", encoding="utf-8")
        profile = ProfileConfig(name="default", animation_path=asset_path)
        return AppConfig(
            root_dir=root,
            state_dir=root / ".hivemind",
            socket_path=root / ".hivemind" / "socket",
            pi_config_dir=root / ".pi-agent",
            animation_path=asset_path,
            profiles={"default": profile},
        )

    def test_resolve_milli_binary_prefers_path_over_override(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            config = self._config(root)
            config.milli_binary = str(root / "override" / "milli")

            with mock.patch("hivemind.embedded_terminal.shutil.which", return_value="/usr/bin/milli"):
                self.assertEqual(resolve_milli_binary(config), "/usr/bin/milli")

    def test_resolve_milli_binary_uses_override_when_path_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            config = self._config(root)
            override = root / "bin" / "milli"
            override.parent.mkdir(parents=True, exist_ok=True)
            override.write_text("#!/usr/bin/env sh\nexit 0\n", encoding="utf-8")
            override.chmod(override.stat().st_mode | stat.S_IXUSR)
            config.milli_binary = str(override)

            with mock.patch("hivemind.embedded_terminal.shutil.which", return_value=None):
                self.assertEqual(resolve_milli_binary(config), str(override))

    def test_resolve_milli_binary_missing_returns_none(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            config = self._config(root)

            with mock.patch("hivemind.embedded_terminal.shutil.which", return_value=None):
                self.assertIsNone(resolve_milli_binary(config))
                self.assertIsNone(build_milli_play_command(config, "default"))

    def test_start_and_stop_capture_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            script = root / "producer.py"
            script.write_text(
                textwrap.dedent(
                    """
                    import time
                    print("hello from pty", flush=True)
                    time.sleep(1.0)
                    """
                ).strip()
                + "\n",
                encoding="utf-8",
            )

            terminal = EmbeddedTerminal(6, 30)
            self.assertTrue(terminal.start([sys.executable, str(script)]))
            self.addCleanup(terminal.stop)

            _wait_for(lambda: terminal.screen.display[0].startswith("hello from pty"))
            self.assertTrue(terminal.is_running)

            terminal.stop()
            self.assertFalse(terminal.is_running)

    def test_resize_propagates_to_child(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            script = root / "size-watcher.py"
            size_file = root / "size.txt"
            script.write_text(
                textwrap.dedent(
                    f"""
                    import os
                    import signal
                    import time
                    from pathlib import Path

                    target = Path({str(size_file)!r})

                    def write_size(*_args):
                        size = os.get_terminal_size(0)
                        target.write_text(f"{{size.lines}}x{{size.columns}}", encoding="utf-8")

                    signal.signal(signal.SIGWINCH, write_size)
                    write_size()
                    while True:
                        time.sleep(0.1)
                    """
                ).strip()
                + "\n",
                encoding="utf-8",
            )

            terminal = EmbeddedTerminal(4, 10)
            self.assertTrue(terminal.start([sys.executable, str(script)]))
            self.addCleanup(terminal.stop)

            _wait_for(lambda: size_file.read_text(encoding="utf-8") == "4x10")
            terminal.resize(7, 13)
            _wait_for(lambda: size_file.read_text(encoding="utf-8") == "7x13")
            self.assertEqual((terminal.rows, terminal.columns), (7, 13))

    def test_ansi_rendering_uses_color_attributes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            script = root / "color-producer.py"
            script.write_text(
                textwrap.dedent(
                    """
                    import time
                    print("\x1b[31mR\x1b[0m", flush=True)
                    time.sleep(0.5)
                    """
                ).strip()
                + "\n",
                encoding="utf-8",
            )

            terminal = EmbeddedTerminal(3, 10)
            with mock.patch("hivemind.embedded_terminal.curses.has_colors", return_value=True), mock.patch(
                "hivemind.embedded_terminal.curses.start_color"
            ), mock.patch("hivemind.embedded_terminal.curses.use_default_colors"), mock.patch(
                "hivemind.embedded_terminal.curses.init_pair"
            ), mock.patch(
                "hivemind.embedded_terminal.curses.color_pair", side_effect=lambda pair: pair << 8
            ), mock.patch("hivemind.embedded_terminal.curses.COLOR_PAIRS", 64, create=True):
                self.assertTrue(terminal.start([sys.executable, str(script)]))
                self.addCleanup(terminal.stop)

                _wait_for(lambda: terminal.screen.display[0].startswith("R"))
                fake = FakeWindow(3, 10)
                terminal.render(fake)

                self.assertEqual(terminal.screen.buffer[0][0].fg, "red")
                self.assertIn((0, 0), fake.cells)
                self.assertEqual(fake.cells[(0, 0)][0], "R")
                self.assertNotEqual(fake.cells[(0, 0)][1], 0)

    def test_truecolor_yellow_stays_yellow_without_bold(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            script = root / "yellow-producer.py"
            script.write_text(
                textwrap.dedent(
                    """
                    import time
                    print("\x1b[38;2;255;255;0mY\x1b[0m", flush=True)
                    time.sleep(0.5)
                    """
                ).strip()
                + "\n",
                encoding="utf-8",
            )

            terminal = EmbeddedTerminal(3, 10)
            with mock.patch("hivemind.embedded_terminal.curses.has_colors", return_value=True), mock.patch(
                "hivemind.embedded_terminal.curses.start_color"
            ), mock.patch("hivemind.embedded_terminal.curses.use_default_colors"), mock.patch(
                "hivemind.embedded_terminal.curses.init_pair"
            ), mock.patch(
                "hivemind.embedded_terminal.curses.color_pair", side_effect=lambda pair: pair << 8
            ), mock.patch("hivemind.embedded_terminal.curses.COLOR_PAIRS", 64, create=True):
                self.assertTrue(terminal.start([sys.executable, str(script)]))
                self.addCleanup(terminal.stop)

                _wait_for(lambda: terminal.screen.display[0].startswith("Y"))
                cell = terminal.screen.buffer[0][0]
                attr = terminal._cell_attr(cell)
                self.assertEqual(attr, 20 << 8)
                self.assertFalse(attr & curses.A_BOLD)

    def test_render_centers_occupied_content_in_the_widget(self):
        terminal = EmbeddedTerminal(10, 10)
        default_cell = SimpleNamespace(
            data=" ",
            fg="default",
            bg="default",
            bold=False,
            italics=False,
            underscore=False,
            reverse=False,
        )
        content_cell = SimpleNamespace(
            data="X",
            fg="yellow",
            bg="default",
            bold=False,
            italics=False,
            underscore=False,
            reverse=False,
        )
        terminal._screen = SimpleNamespace(default_char=default_cell, buffer={8: {8: content_cell}})

        fake = FakeWindow(10, 10)
        terminal.render(fake, center=True)

        self.assertIn((4, 4), fake.cells)
        self.assertEqual(fake.cells[(4, 4)][0], "X")
        self.assertEqual(fake.cells[(8, 8)][0], " ")

    def test_render_skips_continuation_cells_for_wide_glyphs(self):
        terminal = EmbeddedTerminal(2, 4)
        wide_cell = SimpleNamespace(
            data="漢",
            fg="yellow",
            bg="default",
            bold=False,
            italics=False,
            underscore=False,
            reverse=False,
        )
        continuation_cell = SimpleNamespace(
            data=" ",
            fg="default",
            bg="default",
            bold=False,
            italics=False,
            underscore=False,
            reverse=False,
        )
        terminal._screen = SimpleNamespace(default_char=continuation_cell, buffer={0: {0: wide_cell, 1: continuation_cell}})

        class RecordingWindow:
            def __init__(self, rows: int, cols: int):
                self.rows = rows
                self.cols = cols
                self.calls: list[tuple[int, int, str, int]] = []
                self.cells: dict[tuple[int, int], tuple[str, int]] = {}

            def getmaxyx(self):
                return self.rows, self.cols

            def erase(self):
                self.calls.append((-1, -1, "erase", 0))
                self.cells.clear()

            def addstr(self, y: int, x: int, text: str, attr: int = 0):
                self.calls.append((y, x, text, attr))
                for offset, char in enumerate(text):
                    self.cells[(y, x + offset)] = (char, attr)

        with mock.patch("hivemind.embedded_terminal.curses.has_colors", return_value=True), mock.patch(
            "hivemind.embedded_terminal.curses.start_color"
        ), mock.patch("hivemind.embedded_terminal.curses.use_default_colors"), mock.patch(
            "hivemind.embedded_terminal.curses.init_pair"
        ), mock.patch(
            "hivemind.embedded_terminal.curses.color_pair", side_effect=lambda pair: pair << 8
        ), mock.patch("hivemind.embedded_terminal.curses.COLOR_PAIRS", 64, create=True):
            window = RecordingWindow(2, 4)
            terminal.render(window)

        self.assertTrue(any(call[0] == 0 and call[1] == 0 and call[2] == "漢" for call in window.calls))
        self.assertFalse(any(call[0] == 0 and call[1] == 1 and call[2] == " " for call in window.calls))

    def test_pair_allocation_reserved_range_and_explicit_defaults(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            script = root / "sleep.py"
            script.write_text("import time; time.sleep(0.2)", encoding="utf-8")

            terminal = EmbeddedTerminal(2, 10)
            self.assertTrue(terminal.start([sys.executable, str(script)]))
            self.addCleanup(terminal.stop)

            init_calls: list[tuple[int, int, int]] = []

            def init_pair(pair: int, fg: int, bg: int):
                init_calls.append((pair, fg, bg))

            with mock.patch("hivemind.embedded_terminal.curses.has_colors", return_value=True), mock.patch(
                "hivemind.embedded_terminal.curses.start_color"
            ), mock.patch(
                "hivemind.embedded_terminal.curses.init_pair",
                side_effect=init_pair,
            ), mock.patch(
                "hivemind.embedded_terminal.curses.color_pair", side_effect=lambda pair: pair << 8
            ), mock.patch(
                "hivemind.embedded_terminal.curses.COLOR_PAIRS", 64, create=True
            ):
                fake = FakeWindow(2, 10)
                terminal.render(fake)

            self.assertTrue(init_calls, "Expected curses.init_pair calls during render")
            pairs = [pair for pair, _fg, _bg in init_calls]
            self.assertGreaterEqual(min(pairs), 20)

            # Ensure we never allocate a pair using curses -1.
            for _pair, fg, bg in init_calls:
                self.assertNotEqual(fg, -1)
                self.assertNotEqual(bg, -1)


if __name__ == "__main__":
    unittest.main()
