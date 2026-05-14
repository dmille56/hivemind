from __future__ import annotations

import curses
import json
import socket
import time
from pathlib import Path
import threading
import os
import sys

from .protocol import format_relative_time, indicator_for_state, truncate
from .tmux import current_pane_id


PAIR_BORDER = 1
PAIR_OVERLAY_TITLE = 2
PAIR_OVERLAY_DESC = 3
PAIR_OVERLAY_KEYCAP = 4
PAIR_TAB_SELECTED = 5
PAIR_TEXT = 6


def _clamp_color_index(color: int) -> int:
    return int(color)


def _dlog(msg: str) -> None:
    # Opt-in debug logging: set HIVEMIND_DEBUG=1 to enable.
    if os.getenv("HIVEMIND_DEBUG") == "1":
        print(f"[hivemind sidebar] {msg}", file=sys.stderr, flush=True)


def _ch(name: str, fallback: str) -> str:
    value = getattr(curses, name, None)
    if value is None:
        return fallback
    try:
        codepoint = int(value)
        return chr(codepoint) if 0 <= codepoint <= 0x10FFFF else fallback
    except (TypeError, ValueError, OverflowError):
        return fallback


def _init_theme(theme_name: str) -> None:
    if not curses.has_colors():
        return

    curses.start_color()
    curses.use_default_colors()

    name = (theme_name or "default").strip().lower()

    # curses supports a limited set of colors; these palettes aim for
    # readability and a recognizable "vibe" rather than perfect matching.
    themes: dict[str, dict[int, tuple[int, int]]] = {
        "default": {
            PAIR_BORDER: (curses.COLOR_CYAN, -1),
            PAIR_OVERLAY_TITLE: (curses.COLOR_BLACK, curses.COLOR_CYAN),
            PAIR_OVERLAY_DESC: (curses.COLOR_WHITE, -1),
            PAIR_OVERLAY_KEYCAP: (curses.COLOR_BLACK, curses.COLOR_WHITE),
            PAIR_TAB_SELECTED: (curses.COLOR_BLACK, curses.COLOR_CYAN),
            PAIR_TEXT: (curses.COLOR_WHITE, -1),
        },
        "solarized-dark": {
            PAIR_BORDER: (curses.COLOR_BLUE, -1),
            PAIR_OVERLAY_TITLE: (curses.COLOR_BLACK, curses.COLOR_BLUE),
            PAIR_OVERLAY_DESC: (curses.COLOR_YELLOW, -1),
            PAIR_OVERLAY_KEYCAP: (curses.COLOR_BLACK, curses.COLOR_YELLOW),
            PAIR_TAB_SELECTED: (curses.COLOR_YELLOW, curses.COLOR_BLUE),
            PAIR_TEXT: (curses.COLOR_WHITE, -1),
        },
        "dracula": {
            # Dracula accent is generally perceived as purple/blue in terminals.
            PAIR_BORDER: (curses.COLOR_BLUE, -1),
            PAIR_OVERLAY_TITLE: (curses.COLOR_BLACK, curses.COLOR_BLUE),
            PAIR_OVERLAY_DESC: (curses.COLOR_CYAN, -1),
            PAIR_OVERLAY_KEYCAP: (curses.COLOR_BLACK, curses.COLOR_CYAN),
            PAIR_TAB_SELECTED: (curses.COLOR_BLACK, curses.COLOR_BLUE),
            PAIR_TEXT: (curses.COLOR_WHITE, -1),
        },
    }

    palette = themes.get(name) or themes["default"]
    for pair_idx, (fg, bg) in palette.items():
        curses.init_pair(pair_idx, _clamp_color_index(fg), bg)


def _overlay_progress(state: dict, now: float) -> float:
    started_at = float(state.get("hint_overlay_started_at", 0.0) or 0.0)
    until = float(state.get("hint_overlay_until", 0.0) or 0.0)
    fade_in = 0.18
    fade_out = 0.22

    if started_at <= 0.0:
        return 0.0
    if now < started_at:
        return 0.0
    if now < started_at + fade_in:
        return max(0.0, min(1.0, (now - started_at) / fade_in))
    if now <= until:
        return 1.0
    if now < until + fade_out:
        return max(0.0, min(1.0, 1.0 - ((now - until) / fade_out)))
    return 0.0


def _slide_offset(progress: float, max_rows: int = 2, max_cols: int = 4) -> tuple[int, int]:
    eased = 1.0 - progress
    row_offset = int(round(max_rows * eased))
    col_offset = int(round(max_cols * eased))
    if progress > 0.72:
        settle = (progress - 0.72) / 0.28
        row_offset -= int(round(settle))
        col_offset -= int(round(settle * 2))
    return row_offset, col_offset


def _rpc(socket_path: Path, command: str, payload: dict | None = None, timeout: float = 5.0) -> dict | None:
    payload = payload or {}
    deadline = time.monotonic() + timeout
    while True:
        try:
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
                client.connect(str(socket_path))
                client.sendall((json.dumps({"command": command, "payload": payload}) + "\n").encode("utf-8"))
                data = client.makefile("r", encoding="utf-8").readline()
                return json.loads(data)
        except (FileNotFoundError, ConnectionRefusedError, OSError):
            if time.monotonic() >= deadline:
                return None
            time.sleep(0.1)


def _rpc_status(socket_path: Path, command: str, payload: dict | None = None, timeout: float = 5.0) -> tuple[dict | None, str]:
    response = _rpc(socket_path, command, payload=payload, timeout=timeout)
    if response is None:
        return None, f"rpc:{command} timeout"
    if not response.get("ok", False):
        return response, f"rpc:{command} error"
    return response, f"rpc:{command} ok"


def _sidebar_key_action(key: int) -> tuple[str, str | None, dict | None, bool]:
    if key == -1:
        return "-", None, None, False
    if key == 27:
        return "Esc", None, None, True
    if key == ord("n"):
        return "n", "new", None, False
    if key == ord("x"):
        return "x", "delete", None, False
    if key in (curses.KEY_LEFT, ord("h"), ord(",")):
        return ("h" if key == ord("h") else "," if key == ord(",") else "Left", "prev", None, False)
    if key in (curses.KEY_RIGHT, ord("l"), ord(".")):
        return ("l" if key == ord("l") else "." if key == ord(".") else "Right", "next", None, False)
    if key == ord("t"):
        return "t", "toggle", None, False
    if key == ord("?"):
        return "?", "hints", None, False
    if key == ord("p"):
        return "p", "prompt", {"message": "Continue."}, False
    if key == ord("m"):
        return "m", "music-toggle", None, False
    if key == ord("s"):
        return "s", "music-stop", None, False
    if key == ord("M"):
        return "M", "mute-toggle", None, False
    if ord("1") <= key <= ord("9"):
        return chr(key), "select", {"index": key - ord("1")}, False
    key_name = chr(key) if 32 <= key <= 126 else str(key)
    return key_name, None, None, False


def _watch(socket_path: Path, state_box: dict, stop_event: threading.Event) -> None:
    while not stop_event.is_set():
        try:
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
                client.settimeout(5.0)
                client.connect(str(socket_path))
                client.settimeout(None)
                client.sendall((json.dumps({"command": "watch", "payload": {}}) + "\n").encode("utf-8"))
                file = client.makefile("r", encoding="utf-8")
                _dlog("watch connected")
                while not stop_event.is_set():
                    line = file.readline()
                    if not line:
                        break
                    message = json.loads(line)
                    if isinstance(message, dict) and message.get("state"):
                        state_box["state"] = message["state"]
                        tabs = state_box["state"].get("tabs", []) if isinstance(state_box.get("state"), dict) else []
                        _dlog(
                            "watch state update tabs="
                            + str(len(tabs))
                            + " active_index="
                            + str(state_box["state"].get("active_index"))
                        )
        except (FileNotFoundError, ConnectionRefusedError, OSError, json.JSONDecodeError):
            if stop_event.is_set():
                return
            time.sleep(0.2)


def _render(stdscr, state: dict, animation_index: int, footer_status: str) -> None:
    stdscr.erase()
    height, width = stdscr.getmaxyx()
    tabs = state.get("tabs", [])
    active_index = state.get("active_index", 0)

    # Render tabs vertically (one tab per row). Keep a gap before the details
    # block and avoid drawing over the bottom animation area.
    tab_top = 0
    tab_rows_rendered = 0
    tab_row_limit = max(0, height - 6)

    selected_attr = curses.color_pair(PAIR_TAB_SELECTED) if curses.has_colors() else curses.A_REVERSE
    for index, tab in enumerate(tabs):
        tab_y = tab_top + index
        if tab_y >= tab_row_limit:
            break

        label = f" {tab['title']} [{indicator_for_state(tab['state'])}] "
        attr = selected_attr if index == active_index else curses.A_NORMAL
        if tab.get("state") == "stale":
            attr |= curses.A_BOLD
        elif tab.get("state") == "error":
            attr |= curses.A_UNDERLINE

        stdscr.addstr(tab_y, 0, truncate(label, max(0, width - 1)), attr)
        tab_rows_rendered += 1

    middle_top = tab_rows_rendered + 2
    if tabs:
        tab = tabs[min(active_index, len(tabs) - 1)]
        model = tab.get("model") or "-"
        provider = tab.get("provider") or "-"
        pane_id = tab.get("pane_id") or "-"
        session_name = tab.get("session_name") or tab.get("session_id") or "-"
        audio_bits = []
        if state.get("audio_muted"):
            audio_bits.append("muted")
        if state.get("music_active"):
            audio_bits.append("music")
        audio_state = ", ".join(audio_bits) if audio_bits else "quiet"
        lines = [
            f"Profile: {tab['profile']}",
            f"Model: {model} ({provider})",
            f"State: {tab['state']}",
            f"Pane: {pane_id}",
            f"Session: {session_name}",
            f"Last event: {format_relative_time(float(tab.get('last_event_at', time.time()) or time.time()))}",
            f"Audio: {audio_state}",
            f"Error: {tab.get('last_error') or '-'}",
        ]
    else:
        lines = ["No tabs"]

    if tabs and tabs[min(active_index, len(tabs) - 1)].get("state") == "stale":
        lines.insert(2, "Stale: attention needed")

    for row, line in enumerate(lines, start=middle_top):
        if row >= height - 6:
            break
        text_attr = curses.color_pair(PAIR_TEXT) if curses.has_colors() else 0
        stdscr.addstr(row, 1, truncate(line, max(0, width - 2)), text_attr)

    footer_hint = "? help"
    footer_text = f"Press {footer_hint} | {footer_status}"
    footer_x = max(width - len(footer_text) - 2, 1)
    footer_attr = curses.color_pair(PAIR_BORDER) | curses.A_BOLD if curses.has_colors() else curses.A_BOLD
    if height > 0:
        stdscr.addstr(height - 1, footer_x, footer_text[: max(0, width - footer_x - 1)], footer_attr)

    overlay_progress = _overlay_progress(state, time.time())
    if overlay_progress > 0.0:
        overlay_rows = [
            ("HiveMind", "prefix + h menu"),
            ("h", "toggle sidebar"),
            ("n", "new tab"),
            ("x", "delete tab"),
            (",", "previous tab"),
            (".", "next tab"),
            (("1-9"), "select tab"),
            ("m", "music toggle"),
            ("s", "music stop"),
            ("M", "mute toggle"),
            ("?", "show this overlay"),
            ("q / Esc", "leave HiveMind table"),
        ]
        key_width = max(len(key) for key, _ in overlay_rows)
        desc_width = max(len(desc) for _, desc in overlay_rows)
        overlay_width = min(max(key_width + desc_width + 8, 34), max(34, width - 6))
        overlay_height = min(len(overlay_rows) + 4, max(10, height - 4))
        overlay_width = max(20, int(overlay_width * (0.92 + 0.08 * overlay_progress)))
        overlay_height = max(8, int(overlay_height * (0.92 + 0.08 * overlay_progress)))
        base_row = max((height - overlay_height) // 2, 0)
        base_col = max((width - overlay_width) // 2, 0)
        slide_row, slide_col = _slide_offset(overlay_progress)
        start_row = min(max(base_row + slide_row, 0), max(0, height - overlay_height))
        start_col = min(max(base_col + slide_col, 0), max(0, width - overlay_width))

        corner_tl = _ch("ACS_ULCORNER", "+")
        corner_tr = _ch("ACS_URCORNER", "+")
        corner_bl = _ch("ACS_LLCORNER", "+")
        corner_br = _ch("ACS_LRCORNER", "+")
        horiz = _ch("ACS_HLINE", "-")
        vert = _ch("ACS_VLINE", "|")

        title = " HiveMind controls "
        title_row = start_row + 1
        body_top = start_row + 3
        body_bottom = start_row + overlay_height - 2
        reveal_count = max(1, min(len(overlay_rows) - 1, int((len(overlay_rows) - 1) * overlay_progress + 0.5)))

        for i in range(overlay_height):
            row = start_row + i
            if row >= height:
                continue
            if i == 0:
                stdscr.addstr(
                    row,
                    start_col,
                    corner_tl + horiz * max(0, overlay_width - 2) + corner_tr,
                    curses.color_pair(PAIR_BORDER) | curses.A_BOLD if curses.has_colors() else curses.A_BOLD,
                )
            elif i == overlay_height - 1:
                stdscr.addstr(
                    row,
                    start_col,
                    corner_bl + horiz * max(0, overlay_width - 2) + corner_br,
                    curses.color_pair(PAIR_BORDER) | curses.A_BOLD if curses.has_colors() else curses.A_BOLD,
                )
            else:
                stdscr.addstr(row, start_col, vert, curses.color_pair(PAIR_BORDER) | curses.A_BOLD if curses.has_colors() else curses.A_BOLD)
                stdscr.addstr(row, start_col + overlay_width - 1, vert, curses.color_pair(PAIR_BORDER) | curses.A_BOLD if curses.has_colors() else curses.A_BOLD)
                stdscr.addstr(row, start_col + 1, " " * max(0, overlay_width - 2))

        if title_row < height:
            title_text = title.center(max(0, overlay_width - 2))[: max(0, overlay_width - 2)]
            title_attr = (curses.color_pair(PAIR_OVERLAY_TITLE) | curses.A_BOLD) if curses.has_colors() else curses.A_BOLD
            if overlay_progress < 1.0:
                title_attr |= curses.A_DIM
            stdscr.addstr(title_row, start_col + 1, title_text, title_attr)
        subtitle = "Press q or Esc to return"
        if title_row + 1 < height:
            stdscr.addstr(
                title_row + 1,
                start_col + 2,
                subtitle[: max(0, overlay_width - 4)],
                (curses.color_pair(PAIR_BORDER) | curses.A_DIM) if curses.has_colors() else curses.A_DIM,
            )

        for idx, (key, desc) in enumerate(overlay_rows[1: 1 + reveal_count], start=0):
            row = body_top + idx
            if row >= body_bottom or row >= height:
                break
            key_text = f" {key:<{key_width}} "
            desc_text = f" {desc}"
            row_attr = (curses.color_pair(PAIR_OVERLAY_DESC) if curses.has_colors() else 0) | (curses.A_BOLD if idx == 0 else 0)
            if overlay_progress < 1.0:
                row_attr |= curses.A_DIM
            if curses.has_colors():
                stdscr.addstr(row, start_col + 2, key_text, curses.color_pair(PAIR_OVERLAY_KEYCAP) | curses.A_BOLD)
                stdscr.addstr(row, start_col + 2 + len(key_text), desc_text[: max(0, overlay_width - 4 - len(key_text))], row_attr)
            else:
                stdscr.addstr(row, start_col + 2, key_text + desc_text[: max(0, overlay_width - 4 - len(key_text))], row_attr)

    anim = state.get("animation", {})
    frames = anim.get("frames", [])
    if frames:
        frame = frames[animation_index % len(frames)]
        art = frame.get("lines", [])
    else:
        art = ["(no animation)"]
    box_height = min(len(art) + 2, 8)
    box_width = min(max(len(line) for line in art) + 2, width - 2) if art else 20
    start_row = max(height - box_height - 1, 0)
    start_col = max((width - box_width) // 2, 0)
    for i in range(box_height):
        row = start_row + i
        if row >= height:
            continue
        if i == 0 or i == box_height - 1:
            stdscr.addstr(row, start_col, "+" + "-" * max(0, box_width - 2) + "+")
        else:
            inner = art[i - 1] if i - 1 < len(art) else ""
            stdscr.addstr(row, start_col, "|" + inner.ljust(max(0, box_width - 2))[: max(0, box_width - 2)] + "|")

    stdscr.refresh()


def run_sidebar(socket_path: Path, theme_name: str = "default") -> None:
    def main(stdscr):
        curses.curs_set(0)
        _init_theme(theme_name)
        stdscr.keypad(True)
        stdscr.nodelay(True)
        animation_index = 0
        initial = _rpc(socket_path, "state", timeout=0.5)
        state_box = {"state": (initial or {}).get("state", {})}
        stop_event = threading.Event()
        watcher = threading.Thread(target=_watch, args=(socket_path, state_box, stop_event), daemon=True)
        watcher.start()
        footer_status = "key:- rpc:idle watch:on"
        while True:
            try:
                key = stdscr.getch()
            except curses.error:
                key = -1
            key_name = "-"
            if key == ord("q"):
                break
            key_name, command, payload, ignore = _sidebar_key_action(key)
            if ignore:
                continue
            if command == "new":
                payload = payload or {}
            if command is not None:
                _, footer_status = _rpc_status(socket_path, command, payload)
            elif key != -1:
                footer_status = f"key:{key_name} ignored"
            if key_name != "-" and not footer_status.startswith("key:"):
                footer_status = f"key:{key_name} | {footer_status}"
            state = state_box["state"]
            _render(stdscr, state, animation_index, footer_status)
            animation_index += 1
            time.sleep(0.15)
        stop_event.set()

    curses.wrapper(main)
