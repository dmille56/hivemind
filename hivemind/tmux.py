from __future__ import annotations

import subprocess
from pathlib import Path
from shutil import which
import shlex
import os


REPO_ROOT = Path(__file__).resolve().parents[1]
SIDEBAR_PANE_TITLE = "HiveMind sidebar"


def _tmux_cmd(args: list[str]) -> str:
    arg_str = " ".join(shlex.quote(arg) for arg in args)
    repo = shlex.quote(str(REPO_ROOT))
    shell = (
        f'hm() {{ '
        f'if command -v hivemind >/dev/null 2>&1; then hivemind "$@"; '
        f'else nix run {repo} -- "$@"; fi; }}; '
        # tmux will expand #{pane_id} at runtime.
        f'HM_TMUX_ANCHOR_PANE_ID=#{{pane_id}} hm {arg_str}'
    )
    return "sh -lc " + shlex.quote(shell)


def _tmux_sidebar_cmd() -> str:
    return _tmux_cmd(["sidebar"])


def _tmux_seq(commands: list[list[str]]) -> str:
    arg_calls = "; ".join(f"hm {' '.join(shlex.quote(arg) for arg in cmd)}" for cmd in commands)
    repo = shlex.quote(str(REPO_ROOT))
    shell = (
        f'hm() {{ '
        f'if command -v hivemind >/dev/null 2>&1; then hivemind "$@"; '
        f'else nix run {repo} -- "$@"; fi; }}; '
        # tmux will expand #{pane_id} at runtime.
        f'HM_TMUX_ANCHOR_PANE_ID=#{{pane_id}} {arg_calls}'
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
bind-key -T hivemind m run-shell -b "{_tmux_binding(_tmux_cmd(['ctl', 'music-toggle']))}"
bind-key -T hivemind s run-shell -b "{_tmux_binding(_tmux_cmd(['ctl', 'music-stop']))}"
bind-key -T hivemind M run-shell -b "{_tmux_binding(_tmux_cmd(['ctl', 'mute-toggle']))}"
bind-key -T hivemind Escape switch-client -T prefix
bind-key -T hivemind q switch-client -T prefix
'''.strip() + "\n"


def write_tmux_config(path: Path) -> None:
    path.write_text(TMUX_CONFIG, encoding="utf-8")


def _tmux(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["tmux", *args], check=False, capture_output=True, text=True)


def _tmux_pane_id() -> str | None:
    # Query the pane id of the currently running tmux client.
    # Useful when HiveMind is invoked from inside a pane (e.g. the sidebar).
    res = _tmux("display-message", "-p", "#{pane_id}")
    if res.returncode != 0:
        return None
    pane_id = (res.stdout or "").strip()
    return pane_id or None


def current_pane_id() -> str | None:
    if which("tmux") is None:
        return None
    try:
        return _tmux_pane_id()
    except Exception:
        return None


def select_pane(pane_id: str) -> int:
    if which("tmux") is None:
        return 1
    return _tmux("select-pane", "-t", pane_id).returncode


def kill_pane(pane_id: str) -> int:
    if which("tmux") is None:
        return 1
    return _tmux("kill-pane", "-t", pane_id).returncode


def send_keys(pane_id: str, text: str) -> int:
    if which("tmux") is None:
        return 1
    # Send the text as a single argument, then press Enter.
    safe = (text or "").replace("\n", " ")
    return _tmux("send-keys", "-t", pane_id, "--", safe, "C-m").returncode


def split_agent_pane(
    from_pane_id: str,
    title: str,
    command: list[str],
    cwd: str | None = None,
) -> tuple[int, str | None]:
    if which("tmux") is None:
        return 1, None

    args: list[str] = ["split-window", "-v", "-b", "-P", "-F", "#{pane_id}", "-t", from_pane_id]
    if cwd is not None:
        args.extend(["-c", cwd])
    args.extend(command)
    res = _tmux(*args)
    if res.returncode != 0:
        return res.returncode, None
    pane_id = (res.stdout or "").strip() or None
    if pane_id:
        _tmux("select-pane", "-t", pane_id, "-T", title)
    return 0, pane_id


def _sidebar_pane_path(state_dir: Path | None) -> Path | None:
    if state_dir is None:
        return None
    return state_dir / "sidebar.pane"


def _read_sidebar_pane_id(state_dir: Path | None) -> str | None:
    path = _sidebar_pane_path(state_dir)
    if path is None:
        return None
    try:
        pane_id = path.read_text(encoding="utf-8").strip()
    except OSError:
        return None
    return pane_id or None


def _write_sidebar_pane_id(state_dir: Path | None, pane_id: str) -> None:
    path = _sidebar_pane_path(state_dir)
    if path is None:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(pane_id + "\n", encoding="utf-8")


def _clear_sidebar_pane_id(state_dir: Path | None) -> None:
    path = _sidebar_pane_path(state_dir)
    if path is None:
        return
    try:
        path.unlink()
    except FileNotFoundError:
        pass


def _pane_exists(pane_id: str) -> bool:
    return _tmux("display-message", "-p", "-t", pane_id, "#{pane_id}").returncode == 0


def pane_exists(pane_id: str) -> bool:
    if which("tmux") is None:
        return False
    try:
        return _pane_exists(pane_id)
    except Exception:
        return False


def pane_dead(pane_id: str) -> bool:
    if which("tmux") is None:
        return True
    try:
        res = _tmux("display-message", "-p", "-t", pane_id, "#{pane_dead}")
        if res.returncode != 0:
            return False
        return (res.stdout or "").strip() == "1"
    except Exception:
        return False


def pane_pid(pane_id: str) -> int | None:
    if which("tmux") is None:
        return None
    try:
        res = _tmux("display-message", "-p", "-t", pane_id, "#{pane_pid}")
        if res.returncode != 0:
            return None
        pid_raw = (res.stdout or "").strip()
        if not pid_raw:
            return None
        return int(pid_raw)
    except Exception:
        return None


def pane_current_command(pane_id: str) -> str | None:
    # Current command shown by tmux for the pane.
    if which("tmux") is None:
        return None
    try:
        res = _tmux("display-message", "-p", "-t", pane_id, "#{pane_current_command}")
        if res.returncode != 0:
            return None
        cmd = (res.stdout or "").strip()
        return cmd or None
    except Exception:
        return None


def pid_is_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def pane_is_dead(pane_id: str) -> bool:
    # Primary: tmux dead flag.
    if pane_dead(pane_id):
        return True
    # Secondary: pid liveness (covers cases where tmux hasn't flipped pane_dead yet).
    pid = pane_pid(pane_id)
    if pid is None:
        # If tmux can't provide a pid and also can't provide a current command,
        # treat the pane as dead.
        cmd = pane_current_command(pane_id)
        if cmd is None:
            return True
        return False
    return not pid_is_alive(pid)


def toggle_sidebar_pane(width: int = 48, state_dir: Path | None = None) -> int:
    if which("tmux") is None:
        return 1

    pane_id = _read_sidebar_pane_id(state_dir)
    if pane_id and _pane_exists(pane_id):
        if _tmux("kill-pane", "-t", pane_id).returncode == 0:
            _clear_sidebar_pane_id(state_dir)
            return 0
        _clear_sidebar_pane_id(state_dir)

    panes = _tmux("list-panes", "-a", "-F", "#{pane_id} #{pane_title}")
    if panes.returncode == 0:
        for line in panes.stdout.splitlines():
            candidate_id, _, title = line.partition(" ")
            if title.strip() == SIDEBAR_PANE_TITLE:
                if _tmux("kill-pane", "-t", candidate_id).returncode == 0:
                    _clear_sidebar_pane_id(state_dir)
                return 0

    split = _tmux("split-window", "-h", "-b", "-l", str(width), "-P", "-F", "#{pane_id}", _tmux_sidebar_cmd())
    if split.returncode != 0:
        return split.returncode
    pane_id = split.stdout.strip()
    if pane_id:
        _tmux("select-pane", "-t", pane_id, "-T", SIDEBAR_PANE_TITLE)
        _write_sidebar_pane_id(state_dir, pane_id)
    return 0
