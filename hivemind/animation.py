from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import json


@dataclass
class AnimationFrame:
    lines: list[str]
    delay_ms: int = 120


@dataclass
class AnimationAsset:
    width: int
    height: int
    frames: list[AnimationFrame]

    def frame(self, index: int) -> AnimationFrame:
        return self.frames[index % len(self.frames)]


def default_animation() -> AnimationAsset:
    frames = [
        AnimationFrame(["  /\\  ", " (o.o) ", "  >^<  "], 140),
        AnimationFrame(["  /\\  ", " (o.o) ", "  /v\\  "], 140),
        AnimationFrame(["  /\\  ", " (o.o) ", "  >^<  "], 140),
        AnimationFrame(["  /\\  ", " (o.o) ", "  /v\\  "], 140),
    ]
    return AnimationAsset(width=7, height=3, frames=frames)


def load_animation(path: Path | None) -> AnimationAsset:
    if path is None or not path.exists():
        return default_animation()
    try:
        with path.open("r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError, KeyError, TypeError, ValueError):
        return default_animation()
    frames = [AnimationFrame(lines=list(frame["lines"]), delay_ms=int(frame.get("delay_ms", 120))) for frame in data["frames"]]
    return AnimationAsset(width=int(data.get("width", len(frames[0].lines[0]))), height=int(data.get("height", len(frames[0].lines))), frames=frames)


def clip_lines(lines: list[str], width: int, height: int) -> list[str]:
    clipped = [line[:width].ljust(width) for line in lines[:height]]
    while len(clipped) < height:
        clipped.append(" " * width)
    return clipped


def render_box(asset: AnimationAsset, index: int, width: int, height: int) -> list[str]:
    frame = asset.frame(index)
    lines = clip_lines(frame.lines, min(width - 2, asset.width), min(height - 2, asset.height))
    canvas = [" " * width for _ in range(height)]
    top = max(1, (height - len(lines)) // 2)
    left = max(1, (width - len(lines[0])) // 2)
    canvas[0] = "+" + "-" * (width - 2) + "+"
    for row in range(1, height - 1):
        canvas[row] = "|" + " " * (width - 2) + "|"
    canvas[-1] = "+" + "-" * (width - 2) + "+"
    for row_offset, line in enumerate(lines):
        row = top + row_offset
        if 0 <= row < height - 1:
            prefix = canvas[row][:left]
            suffix = canvas[row][left + len(line):]
            canvas[row] = prefix + line + suffix
    return canvas
