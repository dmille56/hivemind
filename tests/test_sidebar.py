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

    def derwin(self, rows: int, cols: int, top: int, left: int):
        return FakeWindow(rows, cols)

    def box(self):
        pass

    def attrset(self, attr: int):
        pass

    def refresh(self):
        pass


class DummyBottomWidget:
    def sync(self, state: dict, rows: int, cols: int) -> bool:
        return False

    def render(self, window, state: dict, frame_index: int) -> None:
        return None

    def stop(self) -> None:
        return None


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

    def test_render_shows_recent_events_and_unread_counts(self):
        state = {
            "sounds_enabled": True,
            "sounds_volume": 100,
            "music_enabled": True,
            "music_volume": 100,
            "music_active": True,
            "tabs": [
                {
                    "profile": "default",
                    "title": "active",
                    "state": "idle",
                    "unread_count": 0,
                    "last_event_at": 1000.0,
                    "recent_events": [
                        {"type": "session", "summary": "Session ready: abc", "timestamp": 995.0},
                        {"type": "agent_start", "summary": "Agent started", "timestamp": 996.0},
                        {"type": "agent_end", "summary": "Agent finished", "timestamp": 997.0},
                    ],
                    "last_error": None,
                },
                {
                    "profile": "default",
                    "title": "background",
                    "state": "busy",
                    "unread_count": 3,
                    "last_event_at": 1001.0,
                    "recent_events": [],
                    "last_error": None,
                },
            ],
            "active_index": 0,
            "animation": {"frames": []},
        }
        window = FakeWindow(40, 80)

        def collect_lines(cells: dict[tuple[int, int], tuple[str, int]]) -> str:
            rows: dict[int, dict[int, str]] = {}
            for (y, x), (char, _attr) in cells.items():
                rows.setdefault(y, {})[x] = char
            return "\n".join("".join(row[x] for x in sorted(row)) for y, row in sorted(rows.items()))

        with mock.patch("hivemind.sidebar.curses.has_colors", return_value=False), mock.patch(
            "hivemind.sidebar._has_colors", return_value=False
        ):
            from hivemind.sidebar import _render

            _render(window, state, "rpc:state ok", DummyBottomWidget(), 0)

        rendered = collect_lines(window.cells)
        self.assertIn("Audio: sounds on (100%), music on (100%) playing", rendered)
        self.assertIn("·3", rendered)
        self.assertIn("Unread: 0", rendered)
        self.assertIn("Recent:", rendered)
        self.assertIn("Agent started", rendered)
        self.assertIn("Agent finished", rendered)


if __name__ == "__main__":
    unittest.main()
