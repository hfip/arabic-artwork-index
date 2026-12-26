from __future__ import annotations

from typing import Any

from arabic_artwork_index.classify import artwork_available, missing_kinds


def build_gaps(catalog: list[dict[str, Any]], tmdb_enabled: bool) -> list[dict[str, Any]]:
    gaps: list[dict[str, Any]] = []
    for entry in catalog:
        missing = missing_kinds(entry, tmdb_enabled=tmdb_enabled)
        if not missing:
            continue
        external = entry.get("external") or {}
        has_external = artwork_available(external.get("arabic_poster")) or artwork_available(
            external.get("arabic_logo")
        )
        popularity = float(entry.get("popularity") or 0)
        priority = _priority(missing, has_external, popularity, bool(entry.get("tmdb_id")))
        gaps.append(
            {
                "id": entry.get("id"),
                "tmdb_id": entry.get("tmdb_id"),
                "itunes_id": entry.get("itunes_id"),
                "appletv_id": entry.get("appletv_id"),
                "media_type": entry.get("media_type"),
                "title_ar": entry.get("title_ar"),
                "title_en": entry.get("title_en"),
                "year": entry.get("year"),
                "popularity": entry.get("popularity"),
                "missing": missing,
                "external_arabic_artwork": has_external,
                "external_poster_url": (external.get("arabic_poster") or {}).get("url"),
                "external_logo_url": (external.get("arabic_logo") or {}).get("url"),
                "external_sources": entry.get("sources") or [],
                "tmdb_checked": bool(tmdb_enabled and entry.get("tmdb_id")),
                "tmdb_url": entry.get("tmdb_url"),
                "tmdb_images_url": entry.get("tmdb_images_url"),
                "apple_url": entry.get("apple_url"),
                "priority": priority,
                "reason": _reason(missing, has_external, tmdb_enabled, bool(entry.get("tmdb_id"))),
            }
        )
    gaps.sort(key=lambda item: (-item["priority"], -(item.get("popularity") or 0), item.get("title_en") or ""))
    return gaps


def _priority(missing: list[str], has_external: bool, popularity: float, matched_tmdb: bool) -> int:
    score = 10
    if "poster" in missing:
        score += 40
    if "logo" in missing:
        score += 20
    if has_external:
        score += 50
    if matched_tmdb:
        score += 10
    score += min(int(popularity), 30)
    return score


def _reason(missing: list[str], has_external: bool, tmdb_enabled: bool, matched_tmdb: bool) -> str:
    kinds = " و".join("البوستر" if k == "poster" else "الشعار" for k in missing)
    if not tmdb_enabled:
        if has_external:
            return f"عمل فني عربي رسمي متوفر خارجياً، وبانتظار مطابقة TMDB ({kinds})"
        return f"لا يتوفر {kinds} عربي في المصادر المفحوصة بعد"
    if has_external:
        return f"ناقص على TMDB ({kinds}) مع توفر نسخة رسمية خارجية"
    if not matched_tmdb:
        return f"تعذر مطابقة العنوان على TMDB، وناقص {kinds}"
    return f"ناقص على TMDB: {kinds}"
