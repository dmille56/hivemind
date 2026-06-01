from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
import os
import tomllib


@dataclass
class ProfileConfig:
    name: str
    title: str | None = None
    model: str | None = None
    provider: str | None = None
    sounds_enabled: bool = True
    sounds_volume: int = 100
    animation_path: Path | None = None
    create_sound: Path | None = None
    select_sound: Path | None = None
    delete_sound: Path | None = None
    finish_sound: Path | None = None
    permission_request_sound: Path | None = None
    music_path: Path | None = None
    stale_after_seconds: int = 300


@dataclass
class AppConfig:
    root_dir: Path
    state_dir: Path
    socket_path: Path
    pi_config_dir: Path
    animation_path: Path | None = None
    milli_binary: str | None = None
    default_profile: str = "default"
    sidebar_width: int = 48
    stale_after_seconds: int = 300
    music_enabled: bool = True
    music_volume: int = 100
    music_path: Path | None = None
    # Theme name for the curses-based sidebar UI.
    # Built-ins: default, solarized-dark, dracula.
    sidebar_theme: str = "default"
    profiles: dict[str, ProfileConfig] = field(default_factory=dict)

    @property
    def daemon_lock_path(self) -> Path:
        return self.state_dir / "daemon.lock"

    def profile(self, name: str | None = None) -> ProfileConfig:
        key = name or self.default_profile
        if key in self.profiles:
            return self.profiles[key]
        return ProfileConfig(name=key)


def _resolve_path(base: Path, value: str | None) -> Path | None:
    if value is None:
        return None
    path = Path(value)
    if path.is_absolute():
        return path
    return (base / path).resolve()


def _clamp_percent(value: object, default: int = 100) -> int:
    try:
        number = int(value)
    except (TypeError, ValueError):
        return default
    return max(0, min(100, number))


def default_config_path(cwd: Path | None = None) -> Path:
    cwd = cwd or Path.cwd()
    return cwd / "hivemind.toml"


def load_config(path: Path | None = None) -> AppConfig:
    cwd = Path.cwd()
    candidates = []
    if path is not None:
        candidates.append(path)
    candidates.extend(
        [
            default_config_path(cwd),
            cwd / ".hivemind.toml",
            Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "hivemind" / "config.toml",
        ]
    )

    config_path = next((candidate for candidate in candidates if candidate.exists()), None)
    data: dict = {}
    base_dir = cwd
    if config_path is not None:
        base_dir = config_path.parent
        with config_path.open("rb") as handle:
            data = tomllib.load(handle)

    root_dir = cwd
    state_dir = _resolve_path(base_dir, data.get("state_dir")) or (root_dir / ".hivemind")
    socket_path = _resolve_path(base_dir, data.get("socket_path")) or (state_dir / "socket")
    pi_config_dir = _resolve_path(base_dir, data.get("pi_config_dir")) or (Path.home() / ".pi" / "agent")

    app = AppConfig(
        root_dir=root_dir,
        state_dir=state_dir,
        socket_path=socket_path,
        pi_config_dir=pi_config_dir,
        animation_path=_resolve_path(base_dir, data.get("animation_path")),
        milli_binary=str(data.get("milli_binary")) if data.get("milli_binary") is not None else None,
        default_profile=data.get("default_profile", "default"),
        sidebar_width=int(data.get("sidebar_width", 48)),
        stale_after_seconds=int(data.get("stale_after_seconds", 300)),
        music_enabled=bool(data.get("music_enabled", True)),
        music_volume=_clamp_percent(data.get("music_volume", 100)),
        music_path=_resolve_path(base_dir, data.get("music_path")),
        sidebar_theme=str(data.get("sidebar_theme", "default")),
    )

    profiles = data.get("profiles", {}) or {}
    for name, profile_data in profiles.items():
        app.profiles[name] = ProfileConfig(
            name=name,
            title=profile_data.get("title"),
            model=profile_data.get("model"),
            provider=profile_data.get("provider"),
            sounds_enabled=bool(profile_data.get("sounds_enabled", True)),
            sounds_volume=_clamp_percent(profile_data.get("sounds_volume", 100)),
            animation_path=_resolve_path(base_dir, profile_data.get("animation_path")),
            create_sound=_resolve_path(base_dir, profile_data.get("create_sound")),
            select_sound=_resolve_path(base_dir, profile_data.get("select_sound")),
            delete_sound=_resolve_path(base_dir, profile_data.get("delete_sound")),
            finish_sound=_resolve_path(base_dir, profile_data.get("finish_sound")),
            permission_request_sound=_resolve_path(base_dir, profile_data.get("permission_request_sound")),
            music_path=_resolve_path(base_dir, profile_data.get("music_path")),
            stale_after_seconds=int(profile_data.get("stale_after_seconds", app.stale_after_seconds)),
        )

    if app.default_profile not in app.profiles:
        app.profiles[app.default_profile] = ProfileConfig(name=app.default_profile)

    return app
