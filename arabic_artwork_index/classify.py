from __future__ import annotations

from typing import Any


STATUS_COMPLETE = "complete"
STATUS_MISSING_TMDB = "missing_tmdb"
STATUS_EXTERNAL = "external_available"
STATUS_PENDING_TMDB = "pending_tmdb"
STATUS_NO_ARABIC = "no_arabic_artwork"

STATUS_LABELS_AR = {
    STATUS_COMPLETE: "مكتمل",
    STATUS_MISSING_TMDB: "ناقص على TMDB",
    STATUS_EXTERNAL: "متوفر بمصدر خارجي",
    STATUS_PENDING_TMDB: "بانتظار TMDB",
    STATUS_NO_ARABIC: "بدون عمل فني عربي",
}


def artwork_available(block: dict[str, Any] | None) -> bool:
    return bool(block and block.get("available") and (block.get("url") or block.get("count")))


def classify_title(entry: dict[str, Any], tmdb_enabled: bool) -> str:
    tmdb_poster = artwork_available((entry.get("tmdb") or {}).get("arabic_poster"))
    tmdb_logo = artwork_available((entry.get("tmdb") or {}).get("arabic_logo"))
    external_poster = artwork_available((entry.get("external") or {}).get("arabic_poster"))
    external_logo = artwork_available((entry.get("external") or {}).get("arabic_logo"))
    has_external = external_poster or external_logo

    if tmdb_enabled and entry.get("tmdb_id"):
        if tmdb_poster and tmdb_logo:
            return STATUS_COMPLETE
        if has_external:
            return STATUS_EXTERNAL
        return STATUS_MISSING_TMDB

    if has_external:
        return STATUS_EXTERNAL if tmdb_enabled else STATUS_PENDING_TMDB
    if tmdb_enabled:
        return STATUS_MISSING_TMDB
    return STATUS_NO_ARABIC


def missing_kinds(entry: dict[str, Any], tmdb_enabled: bool) -> list[str]:
    missing: list[str] = []
    tmdb = entry.get("tmdb") or {}
    external = entry.get("external") or {}
    poster_ok = artwork_available(tmdb.get("arabic_poster")) if tmdb_enabled else artwork_available(
        tmdb.get("arabic_poster")
    ) or artwork_available(external.get("arabic_poster"))
    logo_ok = artwork_available(tmdb.get("arabic_logo")) if tmdb_enabled else artwork_available(
        tmdb.get("arabic_logo")
    ) or artwork_available(external.get("arabic_logo"))
    if tmdb_enabled:
        poster_ok = artwork_available(tmdb.get("arabic_poster"))
        logo_ok = artwork_available(tmdb.get("arabic_logo"))
    if not poster_ok:
        missing.append("poster")
    if not logo_ok:
        missing.append("logo")
    return missing


def pick_best_image(images: list[dict[str, Any]]) -> dict[str, Any] | None:
    if not images:
        return None

    def score(item: dict[str, Any]) -> tuple:
        width = int(item.get("width") or 0)
        height = int(item.get("height") or 0)
        votes = float(item.get("vote_average") or 0)
        count = int(item.get("vote_count") or 0)
        return (width * height, votes, count)

    return max(images, key=score)


def summarize_tmdb_images(images: list[dict[str, Any]], language: str = "ar") -> dict[str, Any]:
    arabic = [img for img in images if (img.get("iso_639_1") or "").lower() == language]
    best = pick_best_image(arabic)
    if not best:
        return {
            "available": False,
            "count": 0,
            "width": None,
            "height": None,
            "vote_average": None,
            "vote_count": None,
            "file_path": None,
            "url": None,
            "language": language,
        }
    file_path = best.get("file_path")
    return {
        "available": True,
        "count": len(arabic),
        "width": best.get("width"),
        "height": best.get("height"),
        "vote_average": best.get("vote_average"),
        "vote_count": best.get("vote_count"),
        "file_path": file_path,
        "url": f"https://image.tmdb.org/t/p/original{file_path}" if file_path else None,
        "language": language,
        "source": "tmdb",
    }
