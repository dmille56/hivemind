from __future__ import annotations

import subprocess
from pathlib import Path
from shutil import which


TMUX_CONFIG = r'''
# HiveMind tmux bindings
bind-key H run-shell -b "hivemind tmux toggle"
bind-key N run-shell -b "hivemind ctl new"
bind-key X run-shell -b "hivemind ctl delete"
bind-key Tab run-shell -b "hivemind ctl next"
bind-key -n S-Tab run-shell -b "hivemind ctl prev"
bind-key 1 run-shell -b "hivemind ctl select 0"
bind-key 2 run-shell -b "hivemind ctl select 1"
bind-key 3 run-shell -b "hivemind ctl select 2"
bind-key 4 run-shell -b "hivemind ctl select 3"
bind-key 5 run-shell -b "hivemind ctl select 4"
bind-key 6 run-shell -b "hivemind ctl select 5"
bind-key 7 run-shell -b "hivemind ctl select 6"
bind-key 8 run-shell -b "hivemind ctl select 7"
bind-key 9 run-shell -b "hivemind ctl select 8"
'''.strip() + "\n"


def write_tmux_config(path: Path) -> None:
    path.write_text(TMUX_CONFIG, encoding="utf-8")


def _tmux(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["tmux", *args], check=False, capture_output=True, text=True)


def toggle_sidebar_pane(width: int = 48) -> int:
    if which("tmux") is None:
        return 1

    panes = _tmux("list-panes", "-a", "-F", "#{pane_id} #{pane_title}")
    if panes.returncode == 0:
        for line in panes.stdout.splitlines():
            pane_id, _, title = line.partition(" ")
            if title.strip() == "HiveMind":
                _tmux("kill-pane", "-t", pane_id)
                return 0

    split = _tmux("split-window", "-h", "-l", str(width), "-P", "-F", "#{pane_id}", "hivemind sidebar")
    if split.returncode != 0:
        return split.returncode
    pane_id = split.stdout.strip()
    if pane_id:
        _tmux("select-pane", "-t", pane_id, "-T", "HiveMind")
    return 0
