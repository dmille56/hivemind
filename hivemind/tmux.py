from __future__ import annotations

import subprocess
from pathlib import Path
from shutil import which
import shlex
import os


REPO_ROOT = Path(__file__).resolve().parents[1]
SIDEBAR_PANE_TITLE = "HiveMind sidebar"
CONTENT_PANE_TITLE = "HiveMind content"
PARKING_PANE_TITLE = "HiveMind parking"


def _content_pane_path(state_dir: Path | None) -> Path | None:
    if state_dir is None:
        return None
    return state_dir / "content.pane"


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


def _tmux_sidebar_cmd() -> str:
    return _tmux_cmd(["sidebar"])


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
bind-key -T hivemind h run-shell -b "{_tmux_binding(_tmux_seq([['tmux', 'toggle'], ['ctl', 'hints']]))}"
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
bind-key -T hivemind M run-shell -b "{_tmux_binding(_tmux_cmd(['ctl', 'sounds-toggle']))}"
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


def current_session_id() -> str | None:
    if which("tmux") is None:
        return None
    try:
        res = _tmux("display-message", "-p", "#{session_id}")
        if res.returncode != 0:
            return None
        session_id = (res.stdout or "").strip()
        return session_id or None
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
) -> tuple[int, str | None, str | None]:
    if which("tmux") is None:
        return 1, None, None

    # Don't select the newly created pane; we control visibility explicitly
    # via swap-pane when the tab becomes active.
    #
    # Use a horizontal split (-h) because the parking pane may have a
    # minimal height (e.g. 2 rows) when the window isn't the active one.
    args: list[str] = ["split-window", "-h", "-d", "-P", "-F", "#{pane_id}"]
    if cwd is not None:
        args.extend(["-c", cwd])
    args.extend(["-t", from_pane_id])
    args.extend(command)
    res = _tmux(*args)
    if res.returncode != 0:
        stderr = (res.stderr or res.stdout or "").strip() or None
        return res.returncode, None, stderr
    pane_id = (res.stdout or "").strip() or None
    if pane_id:
        _tmux("select-pane", "-t", pane_id, "-T", title)
    return 0, pane_id, None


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


def toggle_sidebar_pane(
    width: int = 48,
    state_dir: Path | None = None,
    session_id: str | None = None,
) -> int:
    if which("tmux") is None:
        return 1

    # Optional scoping to prevent cross-session pane discovery.
    session_id = session_id or current_session_id()

    # The pane focused at the moment of toggling should remain the content pane.
    # When we open the sidebar, tmux will focus the new sidebar pane by default,
    # so we immediately re-select the original pane.
    content_pane_before = current_pane_id()

    pane_id = _read_sidebar_pane_id(state_dir)
    if pane_id and _pane_exists(pane_id):
        if _tmux("kill-pane", "-t", pane_id).returncode == 0:
            _clear_sidebar_pane_id(state_dir)
            if state_dir is not None:
                _content_pane_path(state_dir).unlink(missing_ok=True)
            return 0
        _clear_sidebar_pane_id(state_dir)
        if state_dir is not None:
            _content_pane_path(state_dir).unlink(missing_ok=True)

    panes = _tmux("list-panes", "-a", "-F", "#{pane_id} #{pane_title} #{session_id}")
    if panes.returncode == 0:
        for line in panes.stdout.splitlines():
            left, _, pane_session = line.rpartition(" ")
            if not pane_session:
                continue
            candidate_id, _, title = left.partition(" ")
            if (session_id is None or pane_session.strip() == session_id) and title.strip() == SIDEBAR_PANE_TITLE:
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

        # Restore focus to the original content pane if possible.
        if content_pane_before and _pane_exists(content_pane_before):
            _tmux("select-pane", "-t", content_pane_before)
            _tmux("select-pane", "-t", content_pane_before, "-T", CONTENT_PANE_TITLE)
            if state_dir is not None:
                _content_pane_path(state_dir).write_text(content_pane_before + "\n", encoding="utf-8")
    return 0


def _sidebar_pane_exists(state_dir: Path | None) -> bool:
    pane_id = _read_sidebar_pane_id(state_dir)
    return bool(pane_id and _pane_exists(pane_id))


def read_sidebar_pane_id(state_dir: Path | None) -> str | None:
    pane_id = _read_sidebar_pane_id(state_dir)
    if not pane_id:
        return None
    if not _pane_exists(pane_id):
        return None
    return pane_id


def read_content_pane_id(state_dir: Path | None) -> str | None:
    path = _content_pane_path(state_dir)
    if path is None:
        return None
    try:
        pane_id = path.read_text(encoding="utf-8").strip()
    except OSError:
        return None
    if not pane_id:
        return None
    return pane_id if _pane_exists(pane_id) else None


def write_content_pane_id(state_dir: Path | None, pane_id: str) -> None:
    path = _content_pane_path(state_dir)
    if path is None:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(pane_id + "\n", encoding="utf-8")


def _tmux_current_session_name() -> str | None:
    if which("tmux") is None:
        return None
    res = _tmux("display-message", "-p", "#{session_name}")
    if res.returncode != 0:
        return None
    name = (res.stdout or "").strip()
    return name or None


def _parking_window_name(session_name: str | None = None) -> str | None:
    session = session_name or _tmux_current_session_name()
    if not session:
        return None
    return f"HiveMind parking ({session})"


def pane_session_name(pane_id: str) -> str | None:
    """Return the tmux session name for a specific pane."""
    if which("tmux") is None:
        return None
    res = _tmux("display-message", "-p", "-t", pane_id, "#{session_name}")
    if res.returncode != 0:
        return None
    name = (res.stdout or "").strip()
    return name or None


def _parking_anchor_pane_id(session_name: str | None = None) -> str | None:
    if which("tmux") is None:
        return None

    # Avoid fragile targeting by window name (window name includes spaces /
    # punctuation). Search all panes and filter by pane title.
    panes = _tmux(
        "list-panes",
        "-a",
        "-F",
        "#{pane_id} #{pane_title} #{session_name}",
    )
    if panes.returncode != 0:
        return None

    for line in panes.stdout.splitlines():
        parts = line.split(" ", 2)
        if len(parts) < 2:
            continue
        pane_id = parts[0].strip()
        pane_title = parts[1].strip()
        pane_session = parts[2].strip() if len(parts) == 3 else ""
        if pane_title == PARKING_PANE_TITLE and (not session_name or pane_session == session_name):
            return pane_id or None

    return None


def ensure_parking_anchor_pane(anchor_pane_id: str | None = None) -> str | None:
    """Return a stable offscreen pane id where tab panes are created.

    Implementation: a dedicated tmux window that is not focused by this tool.
    """
    if which("tmux") is None:
        return None

    session_name = None
    if anchor_pane_id:
        session_name = pane_session_name(anchor_pane_id)

    # Prefer whatever parking already exists in the appropriate session.
    existing = _parking_anchor_pane_id(session_name=session_name)
    if existing:
        return existing

    window_name = _parking_window_name(session_name)
    if not window_name:
        return None

    # Create a hidden window with one inert pane.
    # If a previous parking window exists but its inert pane died and the
    # window still has the same name, destroy and recreate.
    # Capture the newly created pane id directly so we don't need to
    # rediscover it by (brittle) naming.
    create_args: list[str] = [
        "new-window",
        "-d",
        "-k",
        "-n",
        window_name,
    ]
    if session_name:
        create_args.extend(["-t", session_name])
    create_args.extend(["-P", "-F", "#{pane_id}", "bash", "-lc", "sleep infinity"])
    create = _tmux(*create_args)
    if create.returncode != 0:
        # Another process may have created it; re-check.
        return _parking_anchor_pane_id(session_name=session_name)

    anchor = (create.stdout or "").strip() or None
    if anchor:
        _tmux("select-pane", "-t", anchor, "-T", PARKING_PANE_TITLE)
        return anchor

    # Fallback: locate via title.
    return _parking_anchor_pane_id(session_name=session_name)


def swap_panes(pane_a: str, pane_b: str) -> int:
    if which("tmux") is None:
        return 1
    if pane_a == pane_b:
        return 0
    return _tmux("swap-pane", "-s", pane_a, "-t", pane_b).returncode


def _pane_window_id(pane_id: str) -> str | None:
    if which("tmux") is None:
        return None
    res = _tmux("display-message", "-p", "-t", pane_id, "#{window_id}")
    if res.returncode != 0:
        return None
    window_id = (res.stdout or "").strip()
    return window_id or None


def pane_window_id(pane_id: str) -> str | None:
    return _pane_window_id(pane_id)


def infer_content_pane_id_from_sidebar(sidebar_pane_id: str) -> str | None:
    """Infer the non-sidebar pane in the sidebar's window."""
    window_id = _pane_window_id(sidebar_pane_id)
    if not window_id:
        return None
    panes = _tmux("list-panes", "-t", window_id, "-F", "#{pane_id}")
    if panes.returncode != 0:
        return None
    for pane in panes.stdout.splitlines():
        pane_id = pane.strip()
        if pane_id and pane_id != sidebar_pane_id:
            return pane_id
    return None


def discover_pane_id_by_title(pane_title: str, session_id: str | None = None) -> str | None:
    """Find a pane by its title.

    If `session_id` is provided, restrict discovery to that tmux session.
    """
    panes = _tmux("list-panes", "-a", "-F", "#{pane_id} #{pane_title} #{session_id}")
    if panes.returncode != 0:
        return None
    for line in panes.stdout.splitlines():
        left, _, pane_session = line.rpartition(" ")
        if not pane_session:
            # Backward/defensive: older list-panes output shape.
            pane_id, _, title = line.partition(" ")
            if title.strip() == pane_title:
                return pane_id
            continue
        pane_id, _, title = left.partition(" ")
        if title.strip() == pane_title and (session_id is None or pane_session.strip() == session_id):
            return pane_id
    return None


def _window_width(pane_id: str) -> int | None:
    if which("tmux") is None:
        return None
    res = _tmux("display-message", "-p", "-t", pane_id, "#{window_width}")
    if res.returncode != 0:
        return None
    raw = (res.stdout or "").strip()
    if not raw:
        return None
    try:
        return int(raw)
    except ValueError:
        return None


def create_content_placeholder_pane(sidebar_pane_id: str, sidebar_width: int) -> str | None:
    if which("tmux") is None:
        return None
    # Create an inert pane to the right of the sidebar.
    window_width = _window_width(sidebar_pane_id)
    # For `split-window -h -l X`, the size applies to the *new pane*.
    # We want the new pane (content) to take most of the space.
    content_width = (window_width - sidebar_width) if window_width is not None else None

    split_args: list[str] = [
        "split-window",
        "-h",
        "-d",
    ]
    if content_width is not None and content_width > 0:
        split_args.extend(["-l", str(content_width)])
    split_args.extend(
        [
            "-P",
            "-F",
            "#{pane_id}",
            "-t",
            sidebar_pane_id,
            "bash",
            "-lc",
            "sleep infinity",
        ]
    )
    split = _tmux(*split_args)
    if split.returncode != 0:
        return None
    pane_id = (split.stdout or "").strip() or None
    if pane_id:
        _tmux("select-pane", "-t", pane_id, "-T", CONTENT_PANE_TITLE)
    return pane_id
