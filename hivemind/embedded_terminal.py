from __future__ import annotations

from collections.abc import Mapping, Sequence
from pathlib import Path
import curses
import errno
import fcntl
import os
import sys
import pty
import select
import shutil
import signal
import struct
import subprocess
import termios
import threading
from typing import Any

try:  # pragma: no cover - exercised in environments that have pyte installed.
    import pyte  # type: ignore[import-not-found]
except ModuleNotFoundError:  # pragma: no cover - our test environment uses the compat layer.
    from . import pyte_compat as pyte


_BASIC_RGB = {
    "black": (0, 0, 0),
    "red": (205, 0, 0),
    "green": (0, 205, 0),
    "brown": (205, 205, 0),
    "yellow": (205, 205, 0),
    "blue": (0, 0, 238),
    "magenta": (205, 0, 205),
    "cyan": (0, 205, 205),
    "white": (229, 229, 229),
}

_COLOR_NAME_TO_CURSES = {
    "black": getattr(curses, "COLOR_BLACK", 0),
    "red": getattr(curses, "COLOR_RED", 1),
    "green": getattr(curses, "COLOR_GREEN", 2),
    "brown": getattr(curses, "COLOR_YELLOW", getattr(curses, "COLOR_BROWN", 3)),
    "yellow": getattr(curses, "COLOR_YELLOW", getattr(curses, "COLOR_BROWN", 3)),
    "blue": getattr(curses, "COLOR_BLUE", 4),
    "magenta": getattr(curses, "COLOR_MAGENTA", 5),
    "cyan": getattr(curses, "COLOR_CYAN", 6),
    "white": getattr(curses, "COLOR_WHITE", 7),
}


def _curses_has_colors() -> bool:
    try:
        return curses.has_colors()
    except curses.error:
        return False


_SIDEBAR_PAIR_SAFE_MIN = 20
_DEFAULT_FG = getattr(curses, "COLOR_WHITE", 7)
_DEFAULT_BG = getattr(curses, "COLOR_BLACK", 0)


def _dlog(msg: str) -> None:
    # Opt-in debug logging: set HIVEMIND_DEBUG=1 to enable.
    if os.getenv("HIVEMIND_DEBUG") == "1":
        print(f"[hivemind embedded_terminal] {msg}", file=sys.stderr, flush=True)


def _parse_rgb_string(value: str) -> tuple[int, int, int] | None:
    text = value.strip().lower()
    if text.startswith("#") and len(text) == 7:
        try:
            return int(text[1:3], 16), int(text[3:5], 16), int(text[5:7], 16)
        except ValueError:
            return None
    if text.startswith("rgb(") and text.endswith(")"):
        payload = text[4:-1]
        parts = [part.strip() for part in payload.split(",")]
        if len(parts) != 3:
            return None
        try:
            return tuple(max(0, min(255, int(part))) for part in parts)  # type: ignore[return-value]
        except ValueError:
            return None
    if text.isdigit():
        return _xterm_256_to_rgb(int(text))
    return None


def _xterm_256_to_rgb(index: int) -> tuple[int, int, int]:
    index = max(0, min(255, int(index)))
    if index < 16:
        palette = [
            (0, 0, 0),
            (205, 0, 0),
            (0, 205, 0),
            (205, 205, 0),
            (0, 0, 238),
            (205, 0, 205),
            (0, 205, 205),
            (229, 229, 229),
            (127, 127, 127),
            (255, 0, 0),
            (0, 255, 0),
            (255, 255, 0),
            (92, 92, 255),
            (255, 0, 255),
            (0, 255, 255),
            (255, 255, 255),
        ]
        return palette[index]
    if index <= 231:
        index -= 16
        r = index // 36
        g = (index % 36) // 6
        b = index % 6
        steps = [0, 95, 135, 175, 215, 255]
        return steps[r], steps[g], steps[b]
    shade = 8 + ((index - 232) * 10)
    return shade, shade, shade


def _rgb_distance_sq(left: tuple[int, int, int], right: tuple[int, int, int]) -> int:
    return sum((l - r) * (l - r) for l, r in zip(left, right, strict=True))


def _color_value_to_curses(value: Any, *, default: int) -> tuple[int, bool]:
    """Map a pyte color value to a curses color index plus a brightness hint.

    This intentionally never returns a "default"/"unset" color (i.e. it never
    yields curses -1). That avoids theme clobbering on Alacritty+tmux.
    """

    if value is None or value == "default":
        return default, False

    rgb: tuple[int, int, int] | None = None
    bright = False

    if isinstance(value, tuple) and len(value) == 3:
        try:
            rgb = tuple(max(0, min(255, int(part))) for part in value)  # type: ignore[return-value]
        except ValueError:
            rgb = None
    elif isinstance(value, list) and len(value) == 3:
        try:
            rgb = tuple(max(0, min(255, int(part))) for part in value)  # type: ignore[return-value]
        except ValueError:
            rgb = None
    elif isinstance(value, int):
        bright = 8 <= value <= 15 or 90 <= value <= 97
        if 0 <= value <= 255:
            rgb = _xterm_256_to_rgb(value)
    elif isinstance(value, str):
        key = value.strip().lower()
        if key.startswith("bright-"):
            bright = True
            key = key.removeprefix("bright-")
        if key in _BASIC_RGB:
            rgb = _BASIC_RGB[key]
        else:
            rgb = _parse_rgb_string(key)

    if rgb is None:
        return default, False

    nearest = min(_BASIC_RGB, key=lambda name: _rgb_distance_sq(rgb, _BASIC_RGB[name]))
    return _COLOR_NAME_TO_CURSES[nearest], bright or (sum(rgb) / 3.0 >= 180)


def resolve_milli_binary(config) -> str | None:
    """Resolve the milli executable using PATH first, then an explicit override."""

    binary = shutil.which("milli")
    if binary:
        return binary

    override = getattr(config, "milli_binary", None)
    if not override:
        return None

    override_path = Path(str(override)).expanduser()
    if override_path.exists() and os.access(override_path, os.X_OK):
        return str(override_path)
    return None


def resolve_milli_asset_path(config, profile_name: str | None) -> Path | None:
    profile = config.profile(profile_name)
    candidate = profile.animation_path
    if candidate is not None and candidate.exists() and candidate.is_file():
        return candidate
    candidate = getattr(config, "animation_path", None)
    if candidate is not None and candidate.exists() and candidate.is_file():
        return candidate
    return None


def build_milli_play_command(config, profile_name: str | None) -> list[str] | None:
    binary = resolve_milli_binary(config)
    asset = resolve_milli_asset_path(config, profile_name)
    if binary is None or asset is None:
        return None
    return [binary, "play", str(asset)]


class EmbeddedTerminal:
    """PTY-backed terminal emulator that captures a child process's screen state."""

    def __init__(self, rows: int, columns: int) -> None:
        self.rows = max(1, int(rows))
        self.columns = max(1, int(columns))
        self._screen = pyte.Screen(self.columns, self.rows)
        self._stream = pyte.ByteStream(self._screen)
        self._master_fd: int | None = None
        self._process: subprocess.Popen[bytes] | None = None
        self._reader: threading.Thread | None = None
        self._stop_event = threading.Event()
        self._lock = threading.RLock()
        self._pair_cache: dict[tuple[int, int], int] = {}
        # Embedded-terminal color pairs must not collide with sidebar theme
        # pairs (which use low IDs like 1..6). We reserve 1..19.
        self._next_pair = _SIDEBAR_PAIR_SAFE_MIN
        self._colors_ready = False

    @property
    def screen(self):
        return self._screen

    @property
    def is_running(self) -> bool:
        return self._process is not None and self._process.poll() is None

    def _ensure_colors_ready(self) -> None:
        if self._colors_ready or not _curses_has_colors():
            return
        try:
            curses.start_color()
        except curses.error:
            return
        self._colors_ready = True

    def _color_pair(self, fg: int, bg: int) -> int:
        if not _curses_has_colors():
            return 0
        key = (fg, bg)
        pair = self._pair_cache.get(key)
        if pair is not None:
            return pair
        max_pairs = int(getattr(curses, "COLOR_PAIRS", 0) or 0)
        if max_pairs <= 1 or self._next_pair >= max_pairs:
            return 0
        pair = self._next_pair
        self._next_pair += 1

        if pair < _SIDEBAR_PAIR_SAFE_MIN:
            _dlog(f"WARNING: embedded terminal allocating color pair id {pair} (reserved < {_SIDEBAR_PAIR_SAFE_MIN})")

        try:
            curses.init_pair(pair, fg, bg)
        except curses.error:
            return 0
        self._pair_cache[key] = pair
        return pair

    def _cell_attr(self, cell: Any) -> int:
        fg, fg_bright = _color_value_to_curses(getattr(cell, "fg", "default"), default=_DEFAULT_FG)
        bg, bg_bright = _color_value_to_curses(getattr(cell, "bg", "default"), default=_DEFAULT_BG)
        reverse = bool(getattr(cell, "reverse", False))
        if reverse:
            fg, bg = bg, fg
            fg_bright, bg_bright = bg_bright, fg_bright
        pair = self._color_pair(fg, bg)
        attr = curses.color_pair(pair) if _curses_has_colors() else 0
        if bool(getattr(cell, "bold", False)) or fg_bright:
            attr |= curses.A_BOLD
        if bool(getattr(cell, "underscore", False)):
            attr |= curses.A_UNDERLINE
        if bool(getattr(cell, "italics", False)) and hasattr(curses, "A_ITALIC"):
            attr |= getattr(curses, "A_ITALIC")
        if bool(getattr(cell, "reverse", False)) and not _curses_has_colors():
            attr |= curses.A_REVERSE
        return attr

    def _apply_pty_size(self, rows: int, columns: int) -> None:
        if self._master_fd is None:
            return
        winsize = struct.pack("HHHH", rows, columns, 0, 0)
        try:
            fcntl.ioctl(self._master_fd, termios.TIOCSWINSZ, winsize)
        except OSError:
            pass

    def start(
        self,
        command: Sequence[str],
        cwd: Path | None = None,
        extra_env: Mapping[str, str] | None = None,
    ) -> bool:
        if not command:
            return False
        self.stop()
        # Reset per-run pair allocation so we never drift into the sidebar range.
        self._pair_cache = {}
        self._next_pair = _SIDEBAR_PAIR_SAFE_MIN
        _dlog(f"pair allocator start offset = {_SIDEBAR_PAIR_SAFE_MIN}")
        self._stop_event = threading.Event()
        with self._lock:
            self._screen = pyte.Screen(self.columns, self.rows)
            self._stream = pyte.ByteStream(self._screen)

        master_fd: int | None = None
        slave_fd: int | None = None
        try:
            master_fd, slave_fd = pty.openpty()
            self._master_fd = master_fd
            with self._lock:
                self._screen.resize(lines=self.rows, columns=self.columns)
            self._apply_pty_size(self.rows, self.columns)

            child_env = os.environ.copy()
            if extra_env:
                child_env.update(extra_env)
            child_env["TERM"] = "xterm-256color"
            child_env.setdefault("COLORTERM", os.environ.get("COLORTERM", "truecolor"))

            self._process = subprocess.Popen(
                list(command),
                stdin=slave_fd,
                stdout=slave_fd,
                stderr=slave_fd,
                cwd=str(cwd) if cwd is not None else None,
                env=child_env,
                start_new_session=True,
                close_fds=True,
            )
        except (FileNotFoundError, OSError, subprocess.SubprocessError):
            self._process = None
            self._master_fd = None
            if master_fd is not None:
                try:
                    os.close(master_fd)
                except OSError:
                    pass
            return False
        finally:
            if slave_fd is not None:
                try:
                    os.close(slave_fd)
                except OSError:
                    pass

        self._reader = threading.Thread(target=self._reader_loop, name="hivemind-embedded-terminal", daemon=True)
        self._reader.start()
        return True

    def stop(self) -> None:
        self._stop_event.set()
        process = self._process
        reader = self._reader
        master_fd = self._master_fd
        self._process = None
        self._reader = None
        self._master_fd = None

        if process is not None and process.poll() is None:
            try:
                os.killpg(process.pid, signal.SIGTERM)
            except OSError:
                try:
                    process.terminate()
                except OSError:
                    pass
            try:
                process.wait(timeout=0.5)
            except subprocess.TimeoutExpired:
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except OSError:
                    try:
                        process.kill()
                    except OSError:
                        pass
                try:
                    process.wait(timeout=0.5)
                except subprocess.TimeoutExpired:
                    pass

        if master_fd is not None:
            try:
                os.close(master_fd)
            except OSError:
                pass

        if reader is not None and reader.is_alive() and threading.current_thread() is not reader:
            reader.join(timeout=0.5)

    def resize(self, rows: int, columns: int) -> None:
        rows = max(1, int(rows))
        columns = max(1, int(columns))
        with self._lock:
            if rows == self.rows and columns == self.columns:
                return
            self.rows = rows
            self.columns = columns
            self._screen.resize(lines=rows, columns=columns)
            self._apply_pty_size(rows, columns)
            if self._process is not None and self._process.poll() is None:
                try:
                    os.killpg(self._process.pid, signal.SIGWINCH)
                except OSError:
                    pass

    def _reader_loop(self) -> None:
        while not self._stop_event.is_set():
            fd = self._master_fd
            if fd is None:
                break
            try:
                ready, _, _ = select.select([fd], [], [], 0.1)
            except (OSError, ValueError):
                break
            if not ready:
                if self._process is not None and self._process.poll() is not None:
                    break
                continue
            try:
                data = os.read(fd, 4096)
            except OSError as exc:
                if exc.errno in {errno.EBADF, errno.EIO}:
                    break
                if self._stop_event.is_set():
                    break
                continue
            if not data:
                break
            with self._lock:
                self._stream.feed(data)

    def render(self, window) -> None:
        """Render the captured terminal screen into a curses window.

        This deliberately fills the widget rectangle (background + spaces)
        before drawing glyph cells, so stale artifacts cannot remain when the
        terminal updates.
        """

        with self._lock:
            self._ensure_colors_ready()
            height, width = window.getmaxyx()
            window.erase()
            rows = min(height, self.rows)
            cols = min(width, self.columns)
            if rows <= 0 or cols <= 0:
                return

            default_attr = self._cell_attr(self._screen.default_char)

            # Fill the whole region with the background.
            for y in range(rows):
                try:
                    window.addstr(y, 0, " " * cols, default_attr)
                except curses.error:
                    pass

            # Draw the glyph cells on top.
            for y in range(rows):
                row = self._screen.buffer.get(y, {})
                for x in range(cols):
                    cell = row.get(x, self._screen.default_char)
                    text = getattr(cell, "data", " ") or " "
                    try:
                        window.addstr(y, x, text, self._cell_attr(cell))
                    except curses.error:
                        pass


__all__ = [
    "EmbeddedTerminal",
    "build_milli_play_command",
    "resolve_milli_asset_path",
    "resolve_milli_binary",
]
