from __future__ import annotations

import argparse
import asyncio
from pathlib import Path
import json
import os
import shlex
import socket
import subprocess
import sys
import time

from .config import load_config
from .daemon import daemon_main, HiveMindDaemon
from .sidebar import run_sidebar
from .proctitle import set_process_title
from .tmux import toggle_sidebar_pane, write_tmux_config


def _is_running(socket_path: Path) -> bool:
    if not socket_path.exists():
        return False
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
            client.settimeout(0.1)
            client.connect(str(socket_path))
        return True
    except OSError:
        return False


def _lock_payload(lock_path: Path) -> dict | None:
    try:
        data = json.loads(lock_path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        return None
    return data if isinstance(data, dict) else None


def _pid_is_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


def _daemon_lock_path(config) -> Path:
    return config.daemon_lock_path


def _daemon_lock_is_recent(lock_path: Path, grace_seconds: float = 10.0) -> bool:
    payload = _lock_payload(lock_path)
    if not payload:
        return False
    started_at = float(payload.get("started_at", 0.0) or 0.0)
    return started_at > 0.0 and (time.time() - started_at) < grace_seconds


def _daemon_lock_is_live(lock_path: Path) -> bool:
    payload = _lock_payload(lock_path)
    if not payload:
        return False
    pid = int(payload.get("pid", 0) or 0)
    if _pid_is_alive(pid):
        return True
    return _daemon_lock_is_recent(lock_path)


def _cleanup_stale_daemon_lock(lock_path: Path) -> None:
    payload = _lock_payload(lock_path)
    if not payload:
        try:
            lock_path.unlink()
        except FileNotFoundError:
            pass
        return
    pid = int(payload.get("pid", 0) or 0)
    if _pid_is_alive(pid) or _daemon_lock_is_recent(lock_path):
        return
    try:
        lock_path.unlink()
    except FileNotFoundError:
        pass


def _write_daemon_lock(lock_path: Path) -> bool:
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps({"pid": os.getpid(), "started_at": time.time()}) + "\n"
    flags = os.O_CREAT | os.O_EXCL | os.O_WRONLY
    try:
        fd = os.open(lock_path, flags, 0o600)
    except FileExistsError:
        return False
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        handle.write(payload)
    return True


def _daemon_debug_state(config) -> dict:
    lock_path = _daemon_lock_path(config)
    lock_payload = _lock_payload(lock_path)
    return {
        "root_dir": str(config.root_dir),
        "state_dir": str(config.state_dir),
        "socket_path": str(config.socket_path),
        "socket_exists": config.socket_path.exists(),
        "socket_live": _is_running(config.socket_path),
        "lock_path": str(lock_path),
        "lock_exists": lock_path.exists(),
        "lock_live": _daemon_lock_is_live(lock_path),
        "lock_payload": lock_payload,
    }


def _ensure_daemon_detached() -> None:
    config = load_config()
    lock_path = _daemon_lock_path(config)
    if _is_running(config.socket_path) or _daemon_lock_is_live(lock_path):
        return
    _cleanup_stale_daemon_lock(lock_path)
    if not _write_daemon_lock(lock_path):
        return
    log_dir = config.state_dir
    log_dir.mkdir(parents=True, exist_ok=True)
    log_path = log_dir / "daemon.log"
    args = ["bash", "-lc", f"exec -a hivemind-daemon {shlex.quote(sys.executable)} -m hivemind.cli daemon"]
    with log_path.open("ab") as log_file:
        subprocess.Popen(
            args,
            cwd=str(config.root_dir),
            stdout=log_file,
            stderr=subprocess.STDOUT,
            start_new_session=True,
            env=os.environ.copy(),
        )


def _send_command(command: str, payload: dict | None = None) -> dict:
    import socket

    config = load_config()
    if not _is_running(config.socket_path):
        _ensure_daemon_detached()
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
        deadline = time.monotonic() + 10
        while True:
            try:
                client.connect(str(config.socket_path))
                break
            except OSError:
                if time.monotonic() > deadline:
                    raise
                time.sleep(0.1)
        client.sendall((json.dumps({"command": command, "payload": payload or {}}) + "\n").encode("utf-8"))
        data = client.makefile("r", encoding="utf-8").readline()
        return json.loads(data)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="hivemind")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("daemon")
    sub.add_parser("sidebar")

    ctl = sub.add_parser("ctl")
    ctl_sub = ctl.add_subparsers(dest="ctl_command", required=True)
    ctl_sub.add_parser("state")
    ctl_sub.add_parser("toggle")
    ctl_sub.add_parser("next")
    ctl_sub.add_parser("prev")
    ctl_sub.add_parser("hints")
    ctl_sub.add_parser("new")
    ctl_sub.add_parser("delete")
    ctl_sub.add_parser("shutdown")
    ctl_sub.add_parser("debug")
    ctl_sub.add_parser("music-toggle")
    ctl_sub.add_parser("music-stop")
    ctl_sub.add_parser("mute-toggle")
    ctl_sub.add_parser("mute")
    ctl_sub.add_parser("unmute")
    select = ctl_sub.add_parser("select")
    select.add_argument("index", type=int)
    prompt = ctl_sub.add_parser("prompt")
    prompt.add_argument("message")
    ctl_sub.add_parser("tmux-config")

    tmux = sub.add_parser("tmux")
    tmux_sub = tmux.add_subparsers(dest="tmux_command", required=True)
    tmux_sub.add_parser("toggle")
    tmux_config = tmux_sub.add_parser("config")
    tmux_config.add_argument("path", nargs="?", default=str(Path.cwd() / "tmux" / "hivemind.tmux"))

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "daemon":
        set_process_title("hivemind-daemon")
        config = load_config()
        if _is_running(config.socket_path):
            return 0
        asyncio.run(daemon_main(config))
        return 0

    if args.command == "sidebar":
        set_process_title("hivemind-sidebar")
        config = load_config()
        _ensure_daemon_detached()
        run_sidebar(config.socket_path)
        return 0

    if args.command == "ctl":
        if args.ctl_command == "tmux-config":
            path = Path.cwd() / "tmux" / "hivemind.tmux"
            path.parent.mkdir(parents=True, exist_ok=True)
            write_tmux_config(path)
            print(path)
            return 0
        if args.ctl_command == "debug":
            config = load_config()
            print(json.dumps(_daemon_debug_state(config), indent=2, sort_keys=True))
            return 0

        payload = None
        if args.ctl_command == "select":
            payload = {"index": args.index}
        elif args.ctl_command == "prompt":
            payload = {"message": args.message}
        elif args.ctl_command == "new":
            anchor = os.environ.get("HM_TMUX_ANCHOR_PANE_ID")
            if anchor:
                payload = {"anchor_pane_id": anchor}
        response = _send_command(args.ctl_command, payload)
        if args.ctl_command == "state":
            print(json.dumps(response, indent=2))
        if not response.get("ok", False) and args.ctl_command != "state":
            print(json.dumps(response, indent=2), file=sys.stderr)
        return 0 if response.get("ok", False) else 1

    if args.command == "tmux":
        if args.tmux_command == "toggle":
            config = load_config()
            _ensure_daemon_detached()
            return toggle_sidebar_pane(config.sidebar_width, config.state_dir)
        if args.tmux_command == "config":
            path = Path(args.path)
            path.parent.mkdir(parents=True, exist_ok=True)
            write_tmux_config(path)
            print(path)
            return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
