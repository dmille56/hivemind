from __future__ import annotations

import curses
import json
import socket
import time
from pathlib import Path

from .protocol import indicator_for_state, truncate


def _rpc(socket_path: Path, command: str, payload: dict | None = None) -> dict:
    payload = payload or {}
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
        client.connect(str(socket_path))
        client.sendall((json.dumps({"command": command, "payload": payload}) + "\n").encode("utf-8"))
        data = client.makefile("r", encoding="utf-8").readline()
        return json.loads(data)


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
        stdscr.nodelay(True)
        animation_index = 0
        last_state = _rpc(socket_path, "state").get("state", {})
        while True:
            try:
                key = stdscr.getch()
            except curses.error:
                key = -1
            if key in (ord("q"), 27):
                break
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
            elif key in (ord("p"),):
                _rpc(socket_path, "prompt", {"message": "Continue."})
            try:
                state = _rpc(socket_path, "state").get("state", last_state)
                last_state = state
            except Exception:
                state = last_state
            _render(stdscr, state, animation_index)
            animation_index += 1
            time.sleep(0.15)

    curses.wrapper(main)
