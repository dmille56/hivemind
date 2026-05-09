from __future__ import annotations

import argparse
import asyncio
from pathlib import Path
import json
import os
import subprocess
import sys
import time

from .config import load_config
from .daemon import daemon_main, HiveMindDaemon
from .sidebar import run_sidebar
from .tmux import toggle_sidebar_pane, write_tmux_config


def _is_running(socket_path: Path) -> bool:
    return socket_path.exists()


def _ensure_daemon_detached() -> None:
    config = load_config()
    if _is_running(config.socket_path):
        return
    log_dir = config.state_dir
    log_dir.mkdir(parents=True, exist_ok=True)
    log_path = log_dir / "daemon.log"
    args = [sys.executable, "-m", "hivemind.cli", "daemon"]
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
        config = load_config()
        if _is_running(config.socket_path):
            return 0
        asyncio.run(daemon_main(config))
        return 0

    if args.command == "sidebar":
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

        payload = None
        if args.ctl_command == "select":
            payload = {"index": args.index}
        elif args.ctl_command == "prompt":
            payload = {"message": args.message}
        response = _send_command(args.ctl_command, payload)
        print(json.dumps(response, indent=2))
        return 0 if response.get("ok", False) else 1

    if args.command == "tmux":
        if args.tmux_command == "toggle":
            config = load_config()
            _ensure_daemon_detached()
            return toggle_sidebar_pane(config.sidebar_width)
        if args.tmux_command == "config":
            path = Path(args.path)
            path.parent.mkdir(parents=True, exist_ok=True)
            write_tmux_config(path)
            print(path)
            return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
