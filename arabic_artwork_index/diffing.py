from __future__ import annotations

import hashlib
import json
from typing import Any

from arabic_artwork_index.textutil import utc_now_iso

TRACKED_ARTWORK_FIELDS = (
    "arabic_poster_url",
    "arabic_logo_url",
    "arabic_backdrop_url",
    "tmdb_poster_count",
    "tmdb_logo_count",
    "status",
    "title_ar",
    "title_en",
)


def catalog_fingerprint(catalog: list[dict[str, Any]]) -> str:
    simplified = []
    for entry in catalog:
        simplified.append({field: _entry_view(entry).get(field) for field in TRACKED_ARTWORK_FIELDS} | {"id": entry.get("id")})
    simplified.sort(key=lambda item: item.get("id") or "")
    blob = json.dumps(simplified, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def diff_catalogs(
    previous: list[dict[str, Any]] | None,
    current: list[dict[str, Any]],
    generated_at: str | None = None,
) -> list[dict[str, Any]]:
    generated_at = generated_at or utc_now_iso()
    previous_map = {item.get("id"): item for item in previous or [] if item.get("id")}
    events: list[dict[str, Any]] = []
    for entry in current:
        entry_id = entry.get("id")
        if not entry_id:
            continue
        view = _entry_view(entry)
        old = previous_map.get(entry_id)
        if not old:
            events.append(
                _event(
                    generated_at,
                    "title_added",
                    entry,
                    "أُضيف عنوان جديد إلى الفهرس",
                )
            )
            if view.get("arabic_poster_url"):
                events.append(
                    _event(
                        generated_at,
                        "arabic_poster_detected",
                        entry,
                        "رُصد بوستر عربي",
                    )
                )
            if view.get("arabic_logo_url"):
                events.append(
                    _event(
                        generated_at,
                        "arabic_logo_detected",
                        entry,
                        "رُصد شعار عربي",
                    )
                )
            continue
        old_view = _entry_view(old)
        if view.get("arabic_poster_url") and view.get("arabic_poster_url") != old_view.get("arabic_poster_url"):
            events.append(_event(generated_at, "arabic_poster_detected", entry, "تحديث بوستر عربي"))
        if view.get("arabic_logo_url") and view.get("arabic_logo_url") != old_view.get("arabic_logo_url"):
            events.append(_event(generated_at, "arabic_logo_detected", entry, "تحديث شعار عربي"))
        if view.get("status") != old_view.get("status"):
            events.append(
                _event(
                    generated_at,
                    "status_changed",
                    entry,
                    f"تغيرت الحالة من {old_view.get('status')} إلى {view.get('status')}",
                )
            )
    return events


def merge_recent_updates(
    previous_events: list[dict[str, Any]] | None,
    new_events: list[dict[str, Any]],
    limit: int = 200,
) -> list[dict[str, Any]]:
    combined = list(new_events) + list(previous_events or [])
    deduped = []
    seen: set[tuple] = set()
    for event in combined:
        key = (event.get("type"), event.get("id"), event.get("artwork_url"), event.get("detected_at"))
        if key in seen:
            continue
        seen.add(key)
        deduped.append(event)
    return deduped[:limit]


def meaningful_change(previous_fingerprint: str | None, current_fingerprint: str) -> bool:
    return previous_fingerprint != current_fingerprint


def _entry_view(entry: dict[str, Any]) -> dict[str, Any]:
    poster = entry.get("arabic_poster") or {}
    logo = entry.get("arabic_logo") or {}
    backdrop = entry.get("arabic_backdrop") or {}
    tmdb = entry.get("tmdb") or {}
    return {
        "arabic_poster_url": poster.get("url"),
        "arabic_logo_url": logo.get("url"),
        "arabic_backdrop_url": backdrop.get("url"),
        "tmdb_poster_count": (tmdb.get("arabic_poster") or {}).get("count"),
        "tmdb_logo_count": (tmdb.get("arabic_logo") or {}).get("count"),
        "status": entry.get("status"),
        "title_ar": entry.get("title_ar"),
        "title_en": entry.get("title_en"),
    }


def _event(detected_at: str, event_type: str, entry: dict[str, Any], message: str) -> dict[str, Any]:
    poster = entry.get("arabic_poster") or {}
    logo = entry.get("arabic_logo") or {}
    artwork_url = poster.get("url") if "poster" in event_type else logo.get("url") if "logo" in event_type else poster.get("url")
    return {
        "detected_at": detected_at,
        "type": event_type,
        "id": entry.get("id"),
        "tmdb_id": entry.get("tmdb_id"),
        "media_type": entry.get("media_type"),
        "title_ar": entry.get("title_ar"),
        "title_en": entry.get("title_en"),
        "year": entry.get("year"),
        "status": entry.get("status"),
        "artwork_url": artwork_url,
        "message_ar": message,
        "tmdb_url": entry.get("tmdb_url"),
        "apple_url": entry.get("apple_url"),
    }
