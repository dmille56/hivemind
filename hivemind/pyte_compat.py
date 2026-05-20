from __future__ import annotations

from collections import namedtuple
import codecs
from dataclasses import dataclass
from typing import Any


Char = namedtuple(
    "Char",
    [
        "data",
        "fg",
        "bg",
        "bold",
        "italics",
        "underscore",
        "strikethrough",
        "reverse",
        "blink",
    ],
)


@dataclass
class Cursor:
    x: int = 0
    y: int = 0
    attrs: Char = Char(" ", "default", "default", False, False, False, False, False, False)
    hidden: bool = False


_BASIC_FG_CODES = {
    30: "black",
    31: "red",
    32: "green",
    33: "brown",
    34: "blue",
    35: "magenta",
    36: "cyan",
    37: "white",
}

_BASIC_BG_CODES = {
    40: "black",
    41: "red",
    42: "green",
    43: "brown",
    44: "blue",
    45: "magenta",
    46: "cyan",
    47: "white",
}

_TEXT_CODES = {
    1: ("bold", True),
    3: ("italics", True),
    4: ("underscore", True),
    5: ("blink", True),
    7: ("reverse", True),
    9: ("strikethrough", True),
    22: ("bold", False),
    23: ("italics", False),
    24: ("underscore", False),
    25: ("blink", False),
    27: ("reverse", False),
    29: ("strikethrough", False),
}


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
    if 16 <= index <= 231:
        index -= 16
        r = index // 36
        g = (index % 36) // 6
        b = index % 6
        steps = [0, 95, 135, 175, 215, 255]
        return steps[r], steps[g], steps[b]
    shade = 8 + ((index - 232) * 10)
    return shade, shade, shade


class Screen:
    def __init__(self, columns: int, lines: int):
        self.columns = max(1, int(columns))
        self.lines = max(1, int(lines))
        self.default_char = Char(" ", "default", "default", False, False, False, False, False, False)
        self.cursor = Cursor(attrs=self.default_char)
        self.buffer: dict[int, dict[int, Char]] = {}
        self._saved_cursor: Cursor | None = None

    @property
    def display(self) -> list[str]:
        lines: list[str] = []
        for y in range(self.lines):
            row = self.buffer.get(y, {})
            chars = [row.get(x, self.default_char).data or " " for x in range(self.columns)]
            lines.append("".join(chars))
        return lines

    def _clear_all(self) -> None:
        self.buffer.clear()
        self.cursor = Cursor(attrs=self.default_char)

    def _clip_cursor(self) -> None:
        self.cursor.x = max(0, min(self.cursor.x, self.columns - 1))
        self.cursor.y = max(0, min(self.cursor.y, self.lines - 1))

    def resize(self, lines: int | None = None, columns: int | None = None) -> None:
        lines = max(1, int(lines if lines is not None else self.lines))
        columns = max(1, int(columns if columns is not None else self.columns))
        if lines == self.lines and columns == self.columns:
            return

        new_buffer: dict[int, dict[int, Char]] = {}
        for y, row in self.buffer.items():
            if y >= lines:
                continue
            new_row = {x: cell for x, cell in row.items() if x < columns}
            if new_row:
                new_buffer[y] = new_row
        self.buffer = new_buffer
        self.lines = lines
        self.columns = columns
        self._clip_cursor()

    def cursor_position(self, row: int | None = None, column: int | None = None) -> None:
        row = 1 if row is None else max(1, int(row))
        column = 1 if column is None else max(1, int(column))
        self.cursor.y = min(self.lines - 1, row - 1)
        self.cursor.x = min(self.columns - 1, column - 1)

    def carriage_return(self) -> None:
        self.cursor.x = 0

    def backspace(self) -> None:
        self.cursor.x = max(0, self.cursor.x - 1)

    def linefeed(self) -> None:
        if self.cursor.y >= self.lines - 1:
            new_buffer: dict[int, dict[int, Char]] = {}
            for y in range(1, self.lines):
                row = self.buffer.get(y, {})
                if row:
                    new_buffer[y - 1] = {x: cell for x, cell in row.items() if x < self.columns}
            self.buffer = new_buffer
            self.cursor.y = self.lines - 1
        else:
            self.cursor.y += 1
        self.cursor.x = 0

    def tab(self) -> None:
        next_stop = ((self.cursor.x // 8) + 1) * 8
        self.cursor.x = min(self.columns, next_stop)

    def draw(self, char: str) -> None:
        if not char:
            return
        if self.cursor.x >= self.columns:
            self.linefeed()
        if self.cursor.y >= self.lines:
            self.cursor.y = self.lines - 1
        row = self.buffer.setdefault(self.cursor.y, {})
        row[self.cursor.x] = self.cursor.attrs._replace(data=char)
        self.cursor.x += 1

    def erase_in_display(self, mode: int = 0) -> None:
        mode = int(mode)
        if mode == 2:
            self._clear_all()
            return
        if mode == 1:
            for y in range(0, self.cursor.y + 1):
                row = self.buffer.get(y)
                if not row:
                    continue
                end = self.cursor.x if y == self.cursor.y else self.columns
                for x in range(0, min(end + 1, self.columns)):
                    row.pop(x, None)
                if not row:
                    self.buffer.pop(y, None)
            return
        for y in range(self.cursor.y, self.lines):
            row = self.buffer.get(y)
            if not row:
                continue
            start = self.cursor.x if y == self.cursor.y else 0
            for x in range(start, self.columns):
                row.pop(x, None)
            if not row:
                self.buffer.pop(y, None)

    def erase_in_line(self, mode: int = 0) -> None:
        mode = int(mode)
        row = self.buffer.get(self.cursor.y)
        if not row:
            if mode == 2:
                self.buffer[self.cursor.y] = {}
            return
        if mode == 2:
            self.buffer[self.cursor.y] = {}
            return
        start = 0 if mode == 1 else self.cursor.x
        end = self.columns if mode == 0 else self.cursor.x + 1
        for x in range(start, end):
            row.pop(x, None)
        if not row:
            self.buffer.pop(self.cursor.y, None)

    def save_cursor(self) -> None:
        self._saved_cursor = Cursor(
            x=self.cursor.x,
            y=self.cursor.y,
            attrs=self.cursor.attrs,
            hidden=self.cursor.hidden,
        )

    def restore_cursor(self) -> None:
        if self._saved_cursor is None:
            return
        self.cursor = Cursor(
            x=self._saved_cursor.x,
            y=self._saved_cursor.y,
            attrs=self._saved_cursor.attrs,
            hidden=self._saved_cursor.hidden,
        )

    def select_graphic_rendition(self, *attrs: Any) -> None:
        replace: dict[str, Any] = {}
        for attr in attrs or (0,):
            if attr == 0:
                replace = self.default_char._asdict()
                continue
            if isinstance(attr, tuple) and len(attr) == 2 and attr[0] in {"fg", "bg"}:
                replace[attr[0]] = attr[1]
                continue
            if attr in _BASIC_FG_CODES:
                replace["fg"] = _BASIC_FG_CODES[attr]
                continue
            if attr in _BASIC_BG_CODES:
                replace["bg"] = _BASIC_BG_CODES[attr]
                continue
            if attr in _TEXT_CODES:
                key, value = _TEXT_CODES[attr]
                replace[key] = value
                continue
            if attr == 39:
                replace["fg"] = "default"
                continue
            if attr == 49:
                replace["bg"] = "default"
                continue
            if attr in {90, 91, 92, 93, 94, 95, 96, 97}:
                replace["fg"] = _BASIC_FG_CODES[30 + (attr - 90)]
                replace["bold"] = True
                continue
            if attr in {100, 101, 102, 103, 104, 105, 106, 107}:
                replace["bg"] = _BASIC_BG_CODES[40 + (attr - 100)]
                continue
        self.cursor.attrs = self.cursor.attrs._replace(**replace)


class ByteStream:
    def __init__(self, screen: Screen):
        self.screen = screen
        self.use_utf8 = True
        self.utf8_decoder = codecs.getincrementaldecoder("utf-8")("replace")
        self._remainder = ""

    def select_other_charset(self, code: str) -> None:
        if code == "@":
            self.use_utf8 = False
            self.utf8_decoder.reset()
        elif code in "G8":
            self.use_utf8 = True

    def feed(self, data: bytes) -> None:
        if self.use_utf8:
            text = self.utf8_decoder.decode(data)
        else:
            text = "".join(map(chr, data))
        self._remainder += text
        self._drain_buffer()

    def _drain_buffer(self) -> None:
        text = self._remainder
        i = 0
        length = len(text)
        while i < length:
            char = text[i]
            if char == "\x1b":
                if i + 1 >= length:
                    break
                next_char = text[i + 1]
                if next_char == "[":
                    j = i + 2
                    while j < length and text[j] not in "@ABCDEFGHIJKLMNOPQRSTUVWXYZ[\\]^_`abcdefghijklmnopqrstuvwxyz{|}~":
                        j += 1
                    if j >= length:
                        break
                    params = text[i + 2 : j]
                    final = text[j]
                    self._handle_csi(params, final)
                    i = j + 1
                    continue
                if next_char == "]":
                    terminator = text.find("\x07", i + 2)
                    if terminator == -1:
                        break
                    i = terminator + 1
                    continue
                i += 2
                continue
            if char == "\n":
                self.screen.linefeed()
            elif char == "\r":
                self.screen.carriage_return()
            elif char == "\b":
                self.screen.backspace()
            elif char == "\t":
                self.screen.tab()
            elif ord(char) >= 32:
                self.screen.draw(char)
            i += 1
        self._remainder = text[i:]

    def _handle_csi(self, params: str, final: str) -> None:
        stripped = params.lstrip("?")
        values = []
        if stripped:
            for raw in stripped.split(";"):
                if not raw:
                    values.append(0)
                    continue
                try:
                    values.append(int(raw))
                except ValueError:
                    values.append(0)
        else:
            values = [0]

        if final == "m":
            attrs: list[Any] = []
            index = 0
            while index < len(values):
                code = values[index]
                if code in {38, 48} and index + 1 < len(values):
                    mode = values[index + 1]
                    if mode == 2 and index + 4 < len(values):
                        rgb = (values[index + 2], values[index + 3], values[index + 4])
                        attrs.append(("fg" if code == 38 else "bg", rgb))
                        index += 5
                        continue
                    if mode == 5 and index + 2 < len(values):
                        rgb = _xterm_256_to_rgb(values[index + 2])
                        attrs.append(("fg" if code == 38 else "bg", rgb))
                        index += 3
                        continue
                attrs.append(code)
                index += 1
            self.screen.select_graphic_rendition(*attrs)
            return

        if final in {"H", "f"}:
            row = values[0] if values else 1
            column = values[1] if len(values) > 1 else 1
            self.screen.cursor_position(row, column)
            return
        if final == "A":
            self.screen.cursor.y = max(0, self.screen.cursor.y - (values[0] if values else 1))
            return
        if final == "B":
            self.screen.cursor.y = min(self.screen.lines - 1, self.screen.cursor.y + (values[0] if values else 1))
            return
        if final == "C":
            self.screen.cursor.x = min(self.screen.columns - 1, self.screen.cursor.x + (values[0] if values else 1))
            return
        if final == "D":
            self.screen.cursor.x = max(0, self.screen.cursor.x - (values[0] if values else 1))
            return
        if final == "J":
            self.screen.erase_in_display(values[0] if values else 0)
            if not values or values[0] == 2:
                self.screen.cursor_position(1, 1)
            return
        if final == "K":
            self.screen.erase_in_line(values[0] if values else 0)
            return
        if final == "s":
            self.screen.save_cursor()
            return
        if final == "u":
            self.screen.restore_cursor()
            return


Stream = ByteStream


__all__ = ["ByteStream", "Char", "Cursor", "Screen", "Stream"]
