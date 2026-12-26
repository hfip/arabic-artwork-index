from __future__ import annotations

import json
import shutil
import sqlite3
from pathlib import Path
from typing import Any

from arabic_artwork_index.classify import STATUS_COMPLETE, artwork_available
from arabic_artwork_index.textutil import utc_now_iso


JSON_FILES = ("catalog.json", "gaps.json", "recent_updates.json", "stats.json")


def write_outputs(
    *,
    data_dir: Path,
    docs_data_dir: Path,
    catalog: list[dict[str, Any]],
    gaps: list[dict[str, Any]],
    recent_updates: list[dict[str, Any]],
    stats: dict[str, Any],
) -> dict[str, Path]:
    data_dir.mkdir(parents=True, exist_ok=True)
    docs_data_dir.mkdir(parents=True, exist_ok=True)
    payloads = {
        "catalog.json": {"generated_at": stats.get("last_updated"), "count": len(catalog), "titles": catalog},
        "gaps.json": {"generated_at": stats.get("last_updated"), "count": len(gaps), "gaps": gaps},
        "recent_updates.json": {
            "generated_at": stats.get("last_updated"),
            "count": len(recent_updates),
            "updates": recent_updates,
        },
        "stats.json": stats,
    }
    written: dict[str, Path] = {}
    for name, payload in payloads.items():
        path = data_dir / name
        _write_json(path, payload)
        shutil.copy2(path, docs_data_dir / name)
        written[name] = path
    sqlite_path = data_dir / "arabic_artwork.sqlite"
    build_sqlite(sqlite_path, catalog)
    shutil.copy2(sqlite_path, docs_data_dir / "arabic_artwork.sqlite")
    written["arabic_artwork.sqlite"] = sqlite_path
    return written


def build_stats(
    catalog: list[dict[str, Any]],
    gaps: list[dict[str, Any]],
    *,
    tmdb_enabled: bool,
    sources: list[str],
) -> dict[str, Any]:
    total = len(catalog)
    posters = sum(1 for item in catalog if artwork_available(item.get("arabic_poster")))
    logos = sum(1 for item in catalog if artwork_available(item.get("arabic_logo")))
    complete = sum(1 for item in catalog if item.get("status") == STATUS_COMPLETE)
    movies = sum(1 for item in catalog if item.get("media_type") == "movie")
    tv = sum(1 for item in catalog if item.get("media_type") == "tv")
    external = sum(
        1
        for item in catalog
        if artwork_available((item.get("external") or {}).get("arabic_poster"))
        or artwork_available((item.get("external") or {}).get("arabic_logo"))
    )
    return {
        "last_updated": utc_now_iso(),
        "tmdb_enabled": tmdb_enabled,
        "sources": sources,
        "total_titles": total,
        "movies": movies,
        "tv_shows": tv,
        "arabic_poster_coverage": posters,
        "arabic_logo_coverage": logos,
        "arabic_poster_coverage_pct": round((posters / total) * 100, 1) if total else 0,
        "arabic_logo_coverage_pct": round((logos / total) * 100, 1) if total else 0,
        "complete_titles": complete,
        "gaps_count": len(gaps),
        "external_arabic_artwork": external,
        "mode": "tmdb+apple" if tmdb_enabled else "apple_public",
    }


def build_sqlite(path: Path, catalog: list[dict[str, Any]]) -> None:
    if path.exists():
        path.unlink()
    conn = sqlite3.connect(path)
    try:
        conn.execute(
            """
            CREATE TABLE titles (
                id TEXT PRIMARY KEY,
                media_type TEXT,
                tmdb_id INTEGER,
                itunes_id INTEGER,
                appletv_id TEXT,
                title_ar TEXT,
                title_en TEXT,
                year INTEGER,
                popularity REAL,
                status TEXT,
                poster_url TEXT,
                logo_url TEXT,
                backdrop_url TEXT,
                poster_width INTEGER,
                poster_height INTEGER,
                tmdb_url TEXT,
                apple_url TEXT,
                sources TEXT,
                updated_at TEXT
            )
            """
        )
        conn.execute("CREATE INDEX idx_titles_tmdb ON titles(tmdb_id)")
        conn.execute("CREATE INDEX idx_titles_status ON titles(status)")
        conn.execute("CREATE INDEX idx_titles_type ON titles(media_type)")
        rows = []
        for item in catalog:
            poster = item.get("arabic_poster") or {}
            logo = item.get("arabic_logo") or {}
            backdrop = item.get("arabic_backdrop") or {}
            rows.append(
                (
                    item.get("id"),
                    item.get("media_type"),
                    item.get("tmdb_id"),
                    item.get("itunes_id"),
                    item.get("appletv_id"),
                    item.get("title_ar"),
                    item.get("title_en"),
                    item.get("year"),
                    item.get("popularity"),
                    item.get("status"),
                    poster.get("url"),
                    logo.get("url"),
                    backdrop.get("url"),
                    poster.get("width"),
                    poster.get("height"),
                    item.get("tmdb_url"),
                    item.get("apple_url"),
                    ",".join(item.get("sources") or []),
                    item.get("updated_at"),
                )
            )
        conn.executemany(
            """
            INSERT INTO titles VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            """,
            rows,
        )
        conn.commit()
    finally:
        conn.close()


def load_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def _write_json(path: Path, payload: Any) -> None:
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
