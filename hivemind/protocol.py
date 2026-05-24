from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any


TAB_STATES = {
    "new": "new",
    "idle": "idle",
    "busy": "busy",
    "tool": "tool",
    "requesting_permissions": "requesting_permissions",
    "stale": "stale",
    "error": "error",
}


def now_ts() -> float:
    return datetime.now(timezone.utc).timestamp()


def indicator_for_state(state: str) -> str:
    return {
        "new": "new",
        "idle": "idle",
        "busy": "busy",
        "tool": "tool",
        "requesting_permissions": "perm",
        "stale": "stale",
        "error": "err",
    }.get(state, state)


def parse_json_line(line: str) -> dict[str, Any] | None:
    import json

    line = line.strip()
    if not line:
        return None
    try:
        data = json.loads(line)
    except json.JSONDecodeError:
        return None
    return data if isinstance(data, dict) else None


def truncate(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    return text[: max(0, limit - 1)] + "…"


def format_relative_time(then_ts: float, now_ts_value: float | None = None) -> str:
    now_ts_value = now_ts_value if now_ts_value is not None else now_ts()
    delta = max(0, int(now_ts_value - then_ts))
    if delta < 5:
        return "just now"
    if delta < 60:
        return f"{delta}s ago"
    minutes, seconds = divmod(delta, 60)
    if minutes < 60:
        return f"{minutes}m {seconds:02d}s ago"
    hours, minutes = divmod(minutes, 60)
    return f"{hours}h {minutes:02d}m ago"


@dataclass
class TabSnapshot:
    id: str
    title: str
    profile: str
    model: str | None
    provider: str | None
    state: str
    last_event_at: float
    pane_id: str | None = None
    session_name: str | None = None
    session_id: str | None = None
    session_file: str | None = None
    last_error: str | None = None
    unread_count: int = 0
    recent_events: list[dict[str, Any]] = field(default_factory=list)
