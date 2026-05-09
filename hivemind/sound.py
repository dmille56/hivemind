from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import subprocess
from shutil import which


@dataclass
class AudioBackend:
    player: str | None

    @classmethod
    def detect(cls) -> "AudioBackend":
        for player in ("mpv", "ffplay", "paplay", "aplay"):
            if which(player):
                return cls(player=player)
        return cls(player=None)

    def can_play(self) -> bool:
        return self.player is not None

    def play(self, path: Path, loop: bool = False) -> None:
        if self.player is None or not path.exists():
            return
        args = [self.player]
        if self.player == "mpv":
            args += ["--really-quiet", "--no-terminal"]
            if loop:
                args += ["--loop-file=inf"]
        elif self.player == "ffplay":
            args += ["-nodisp", "-loglevel", "quiet", "-autoexit"]
            if loop:
                args += ["-loop", "0"]
        args.append(str(path))
        subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


class SoundManager:
    def __init__(self) -> None:
        self.backend = AudioBackend.detect()
        self.music_process: subprocess.Popen[str] | None = None

    def play_sound(self, path: Path | None) -> None:
        if path is None:
            return
        self.backend.play(path, loop=False)

    def start_music(self, path: Path | None) -> None:
        if path is None or not path.exists() or self.backend.player is None:
            return
        self.stop_music()
        if self.backend.player == "mpv":
            self.music_process = subprocess.Popen(
                ["mpv", "--really-quiet", "--no-terminal", "--loop-file=inf", str(path)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                text=True,
            )
            return
        if self.backend.player == "ffplay":
            self.music_process = subprocess.Popen(
                ["ffplay", "-nodisp", "-loglevel", "quiet", "-autoexit", "-loop", "0", str(path)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                text=True,
            )

    def stop_music(self) -> None:
        if self.music_process and self.music_process.poll() is None:
            self.music_process.terminate()
        self.music_process = None
