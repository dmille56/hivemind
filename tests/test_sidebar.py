from __future__ import annotations

from pathlib import Path
import tempfile
import unittest
from unittest import mock

from hivemind.config import AppConfig, ProfileConfig
from hivemind.sidebar import _BottomWidgetController, _panel_geometry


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


class SidebarWidgetTests(unittest.TestCase):
    def test_panel_geometry_centers_the_bottom_widget(self):
        top, left, panel_height, panel_width, inner_height, inner_width = _panel_geometry(24, 80)
        self.assertEqual((top, left, panel_height, panel_width), (11, 10, 12, 60))
        self.assertEqual((inner_height, inner_width), (10, 58))

    def test_fallback_animation_renders_when_milli_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            config = AppConfig(
                root_dir=root,
                state_dir=root / ".hivemind",
                socket_path=root / ".hivemind" / "socket",
                pi_config_dir=root / ".pi-agent",
                profiles={"default": ProfileConfig(name="default")},
            )
            controller = _BottomWidgetController(config)
            state = {
                "tabs": [{"profile": "default", "title": "default", "state": "idle"}],
                "active_index": 0,
                "animation": {"frames": [{"lines": ["abc"], "delay_ms": 120}]},
            }

            with mock.patch("hivemind.sidebar.build_milli_play_command", return_value=None):
                self.assertFalse(controller.sync(state, 5, 10))
                window = FakeWindow(5, 10)
                controller.render(window, state, 0)

            rendered = "".join(char for char, _attr in window.cells.values())
            self.assertIn("abc", rendered)
            self.assertGreater(len(window.cells), 0)


if __name__ == "__main__":
    unittest.main()
