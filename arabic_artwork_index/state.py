from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any


def load_state(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {"titles": {}, "fingerprint": None, "last_run": None}
    return json.loads(path.read_text(encoding="utf-8"))


def save_state(path: Path, state: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def is_fresh(record: dict[str, Any] | None, refresh_hours: int) -> bool:
    if not record or not record.get("scanned_at"):
        return False
    try:
        scanned = datetime.fromisoformat(record["scanned_at"].replace("Z", "+00:00"))
    except ValueError:
        return False
    return datetime.now(timezone.utc) - scanned < timedelta(hours=refresh_hours)
