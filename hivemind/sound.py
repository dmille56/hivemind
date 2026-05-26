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

    def play(self, path: Path, loop: bool = False, volume: int = 100) -> None:
        if self.player is None or not path.exists():
            return
        args = [self.player]
        if self.player == "mpv":
            args += ["--really-quiet", "--no-terminal"]
            if volume != 100:
                args.append(f"--volume={max(0, min(100, volume))}")
            if loop:
                args += ["--loop-file=inf"]
        elif self.player == "ffplay":
            args += ["-nodisp", "-loglevel", "quiet", "-autoexit"]
            if volume != 100:
                args += ["-volume", str(max(0, min(100, volume)))]
            if loop:
                args += ["-loop", "0"]
        args.append(str(path))
        subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


class SoundManager:
    def __init__(self) -> None:
        self.backend = AudioBackend.detect()
        self.music_process: subprocess.Popen[str] | None = None

    @property
    def music_active(self) -> bool:
        return self.music_process is not None and self.music_process.poll() is None

    def play_sound(self, path: Path | None, *, enabled: bool = True, volume: int = 100) -> None:
        if path is None or not enabled or volume <= 0:
            return
        self.backend.play(path, loop=False, volume=volume)

    def start_music(self, path: Path | None, *, enabled: bool = True, volume: int = 100) -> None:
        if not enabled or path is None or not path.exists() or self.backend.player is None or volume <= 0:
            self.stop_music()
            return
        self.stop_music()
        volume = max(0, min(100, volume))
        if self.backend.player == "mpv":
            self.music_process = subprocess.Popen(
                [
                    "mpv",
                    "--really-quiet",
                    "--no-terminal",
                    f"--volume={volume}",
                    "--loop-file=inf",
                    str(path),
                ],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                text=True,
            )
            return
        if self.backend.player == "ffplay":
            self.music_process = subprocess.Popen(
                [
                    "ffplay",
                    "-nodisp",
                    "-loglevel",
                    "quiet",
                    "-autoexit",
                    "-volume",
                    str(volume),
                    "-loop",
                    "0",
                    str(path),
                ],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                text=True,
            )

    def stop_music(self) -> None:
        if self.music_process and self.music_process.poll() is None:
            self.music_process.terminate()
        self.music_process = None
