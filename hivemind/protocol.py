from __future__ import annotations

from dataclasses import dataclass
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


@dataclass
class TabSnapshot:
    id: str
    title: str
    profile: str
    state: str
    last_event_at: float
    session_id: str | None = None
    session_file: str | None = None
    last_error: str | None = None
