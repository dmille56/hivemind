from __future__ import annotations

import curses
import json
import socket
import time
from pathlib import Path

from .protocol import indicator_for_state, truncate


def _ch(name: str, fallback: str) -> str:
    value = getattr(curses, name, None)
    if value is None:
        return fallback
    try:
        codepoint = int(value)
        return chr(codepoint) if 0 <= codepoint <= 0x10FFFF else fallback
    except (TypeError, ValueError, OverflowError):
        return fallback


def _init_theme() -> None:
    if not curses.has_colors():
        return
    curses.start_color()
    curses.use_default_colors()
    curses.init_pair(1, curses.COLOR_CYAN, -1)
    curses.init_pair(2, curses.COLOR_BLACK, curses.COLOR_CYAN)
    curses.init_pair(3, curses.COLOR_WHITE, -1)
    curses.init_pair(4, curses.COLOR_BLACK, curses.COLOR_WHITE)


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


def _render(stdscr, state: dict, animation_index: int) -> None:
    stdscr.erase()
    height, width = stdscr.getmaxyx()
    tabs = state.get("tabs", [])
    active_index = state.get("active_index", 0)
    top = 0
    x = 0
    for index, tab in enumerate(tabs):
        label = f" {tab['title']} [{indicator_for_state(tab['state'])}] "
        if x + len(label) >= width:
            break
        attr = curses.A_REVERSE if index == active_index else curses.A_NORMAL
        stdscr.addstr(top, x, label, attr)
        x += len(label)

    middle_top = 2
    if tabs:
        tab = tabs[min(active_index, len(tabs) - 1)]
        lines = [
            f"Profile: {tab['profile']}",
            f"State: {tab['state']}",
            f"Session: {tab.get('session_id') or '-'}",
            f"Error: {tab.get('last_error') or '-'}",
        ]
    else:
        lines = ["No tabs"]

    for row, line in enumerate(lines, start=middle_top):
        if row >= height - 6:
            break
        stdscr.addstr(row, 1, truncate(line, max(0, width - 2)))

    footer_hint = "? help"
    footer_text = f"Press {footer_hint}"
    footer_x = max(width - len(footer_text) - 2, 1)
    footer_attr = curses.color_pair(1) | curses.A_BOLD if curses.has_colors() else curses.A_BOLD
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
                stdscr.addstr(row, start_col, corner_tl + horiz * max(0, overlay_width - 2) + corner_tr, curses.color_pair(1) | curses.A_BOLD if curses.has_colors() else curses.A_BOLD)
            elif i == overlay_height - 1:
                stdscr.addstr(row, start_col, corner_bl + horiz * max(0, overlay_width - 2) + corner_br, curses.color_pair(1) | curses.A_BOLD if curses.has_colors() else curses.A_BOLD)
            else:
                stdscr.addstr(row, start_col, vert, curses.color_pair(1) | curses.A_BOLD if curses.has_colors() else curses.A_BOLD)
                stdscr.addstr(row, start_col + overlay_width - 1, vert, curses.color_pair(1) | curses.A_BOLD if curses.has_colors() else curses.A_BOLD)
                stdscr.addstr(row, start_col + 1, " " * max(0, overlay_width - 2))

        if title_row < height:
            title_text = title.center(max(0, overlay_width - 2))[: max(0, overlay_width - 2)]
            title_attr = (curses.color_pair(2) | curses.A_BOLD) if curses.has_colors() else curses.A_BOLD
            if overlay_progress < 1.0:
                title_attr |= curses.A_DIM
            stdscr.addstr(title_row, start_col + 1, title_text, title_attr)
        subtitle = "Press q or Esc to return"
        if title_row + 1 < height:
            stdscr.addstr(
                title_row + 1,
                start_col + 2,
                subtitle[: max(0, overlay_width - 4)],
                (curses.color_pair(1) | curses.A_DIM) if curses.has_colors() else curses.A_DIM,
            )

        for idx, (key, desc) in enumerate(overlay_rows[1: 1 + reveal_count], start=0):
            row = body_top + idx
            if row >= body_bottom or row >= height:
                break
            key_text = f" {key:<{key_width}} "
            desc_text = f" {desc}"
            row_attr = (curses.color_pair(3) if curses.has_colors() else 0) | (curses.A_BOLD if idx == 0 else 0)
            if overlay_progress < 1.0:
                row_attr |= curses.A_DIM
            if curses.has_colors():
                stdscr.addstr(row, start_col + 2, key_text, curses.color_pair(4) | curses.A_BOLD)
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


def run_sidebar(socket_path: Path) -> None:
    def main(stdscr):
        curses.curs_set(0)
        _init_theme()
        stdscr.nodelay(True)
        animation_index = 0
        initial = _rpc(socket_path, "state", timeout=0.5)
        last_state = (initial or {}).get("state", {})
        while True:
            try:
                key = stdscr.getch()
            except curses.error:
                key = -1
            if key == ord("q"):
                break
            if key == 27:
                # Ignore bare Esc so tmux launch doesn't immediately close the pane.
                continue
            if key in (ord("n"),):
                _rpc(socket_path, "new")
            elif key in (ord("x"),):
                _rpc(socket_path, "delete")
            elif key in (curses.KEY_LEFT, ord("h")):
                _rpc(socket_path, "prev")
            elif key in (curses.KEY_RIGHT, ord("l")):
                _rpc(socket_path, "next")
            elif key in (ord("t"),):
                _rpc(socket_path, "toggle")
            elif key in (ord("?"),):
                _rpc(socket_path, "hints")
            elif key in (ord("p"),):
                _rpc(socket_path, "prompt", {"message": "Continue."})
            response = _rpc(socket_path, "state", timeout=0.25)
            if response is not None:
                state = response.get("state", last_state)
                last_state = state
            else:
                state = last_state
            _render(stdscr, state, animation_index)
            animation_index += 1
            time.sleep(0.15)

    curses.wrapper(main)
