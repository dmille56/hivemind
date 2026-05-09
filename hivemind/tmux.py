from __future__ import annotations

import subprocess
from pathlib import Path
from shutil import which
import shlex


REPO_ROOT = Path(__file__).resolve().parents[1]


def _tmux_cmd(args: list[str]) -> str:
    arg_str = " ".join(shlex.quote(arg) for arg in args)
    repo = shlex.quote(str(REPO_ROOT))
    shell = (
        f'hm() {{ '
        f'if command -v hivemind >/dev/null 2>&1; then hivemind "$@"; '
        f'else nix run {repo} -- "$@"; fi; }}; '
        f'hm {arg_str}'
    )
    return "sh -lc " + shlex.quote(shell)


def _tmux_seq(commands: list[list[str]]) -> str:
    arg_calls = "; ".join(f"hm {' '.join(shlex.quote(arg) for arg in cmd)}" for cmd in commands)
    repo = shlex.quote(str(REPO_ROOT))
    shell = (
        f'hm() {{ '
        f'if command -v hivemind >/dev/null 2>&1; then hivemind "$@"; '
        f'else nix run {repo} -- "$@"; fi; }}; '
        f'{arg_calls}'
    )
    return "sh -lc " + shlex.quote(shell)


def _tmux_binding(command: str) -> str:
    return command.replace('"', '\\"')


TMUX_CONFIG = f'''
# HiveMind tmux bindings
# prefix + h opens the HiveMind table.
bind-key -T prefix h switch-client -T hivemind

# HiveMind table: one keystroke after prefix + h.
bind-key -T hivemind h run-shell -b "{_tmux_binding(_tmux_seq([['ctl', 'hints'], ['tmux', 'toggle']]))}"
bind-key -T hivemind n run-shell -b "{_tmux_binding(_tmux_cmd(['ctl', 'new']))}"
bind-key -T hivemind x run-shell -b "{_tmux_binding(_tmux_cmd(['ctl', 'delete']))}"
bind-key -T hivemind , run-shell -b "{_tmux_binding(_tmux_cmd(['ctl', 'prev']))}"
bind-key -T hivemind . run-shell -b "{_tmux_binding(_tmux_cmd(['ctl', 'next']))}"
bind-key -T hivemind 1 run-shell -b "{_tmux_binding(_tmux_cmd(['ctl', 'select', '0']))}"
bind-key -T hivemind 2 run-shell -b "{_tmux_binding(_tmux_cmd(['ctl', 'select', '1']))}"
bind-key -T hivemind 3 run-shell -b "{_tmux_binding(_tmux_cmd(['ctl', 'select', '2']))}"
bind-key -T hivemind 4 run-shell -b "{_tmux_binding(_tmux_cmd(['ctl', 'select', '3']))}"
bind-key -T hivemind 5 run-shell -b "{_tmux_binding(_tmux_cmd(['ctl', 'select', '4']))}"
bind-key -T hivemind 6 run-shell -b "{_tmux_binding(_tmux_cmd(['ctl', 'select', '5']))}"
bind-key -T hivemind 7 run-shell -b "{_tmux_binding(_tmux_cmd(['ctl', 'select', '6']))}"
bind-key -T hivemind 8 run-shell -b "{_tmux_binding(_tmux_cmd(['ctl', 'select', '7']))}"
bind-key -T hivemind 9 run-shell -b "{_tmux_binding(_tmux_cmd(['ctl', 'select', '8']))}"
bind-key -T hivemind ? run-shell -b "{_tmux_binding(_tmux_cmd(['ctl', 'hints']))}"
bind-key -T hivemind Escape switch-client -T prefix
bind-key -T hivemind q switch-client -T prefix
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

    split = _tmux("split-window", "-h", "-b", "-l", str(width), "-P", "-F", "#{pane_id}", "hivemind sidebar")
    if split.returncode != 0:
        return split.returncode
    pane_id = split.stdout.strip()
    if pane_id:
        _tmux("select-pane", "-t", pane_id, "-T", "HiveMind")
    return 0
