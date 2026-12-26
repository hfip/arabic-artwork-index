from arabic_artwork_index.classify import (
    STATUS_COMPLETE,
    STATUS_EXTERNAL,
    STATUS_MISSING_TMDB,
    STATUS_PENDING_TMDB,
    classify_title,
    missing_kinds,
    summarize_tmdb_images,
)
from arabic_artwork_index.tmdb import parse_tmdb_images_payload
import json
from pathlib import Path

FIXTURES = Path(__file__).parent / "fixtures"


def test_complete_when_tmdb_has_arabic_poster_and_logo():
    entry = {
        "tmdb_id": 1,
        "tmdb": {
            "arabic_poster": {"available": True, "url": "https://image.tmdb.org/p.jpg", "count": 1},
            "arabic_logo": {"available": True, "url": "https://image.tmdb.org/l.png", "count": 1},
        },
        "external": {"arabic_poster": {"available": False}, "arabic_logo": {"available": False}},
    }
    assert classify_title(entry, tmdb_enabled=True) == STATUS_COMPLETE
    assert missing_kinds(entry, tmdb_enabled=True) == []


def test_external_gap_when_tmdb_missing_but_apple_has_arabic_poster():
    entry = {
        "tmdb_id": 2,
        "tmdb": {
            "arabic_poster": {"available": False, "count": 0},
            "arabic_logo": {"available": False, "count": 0},
        },
        "external": {
            "arabic_poster": {"available": True, "url": "https://mzstatic/ar.jpg", "count": 1},
            "arabic_logo": {"available": False},
        },
    }
    assert classify_title(entry, tmdb_enabled=True) == STATUS_EXTERNAL
    assert missing_kinds(entry, tmdb_enabled=True) == ["poster", "logo"]


def test_missing_tmdb_without_external_artwork():
    entry = {
        "tmdb_id": 3,
        "tmdb": {
            "arabic_poster": {"available": True, "url": "p", "count": 1},
            "arabic_logo": {"available": False},
        },
        "external": {"arabic_poster": {"available": False}, "arabic_logo": {"available": False}},
    }
    assert classify_title(entry, tmdb_enabled=True) == STATUS_MISSING_TMDB
    assert missing_kinds(entry, tmdb_enabled=True) == ["logo"]


def test_pending_tmdb_in_public_apple_mode():
    entry = {
        "tmdb": {},
        "external": {
            "arabic_poster": {"available": True, "url": "https://mzstatic/ar.jpg", "count": 1},
            "arabic_logo": {"available": False},
        },
    }
    assert classify_title(entry, tmdb_enabled=False) == STATUS_PENDING_TMDB


def test_summarize_picks_highest_resolution_arabic_poster():
    payload = json.loads((FIXTURES / "tmdb_images.json").read_text(encoding="utf-8"))
    posters = summarize_tmdb_images(payload["posters"])
    assert posters["available"] is True
    assert posters["count"] == 2
    assert posters["file_path"] == "/ar-poster.jpg"
    assert posters["width"] == 2000
    parsed = parse_tmdb_images_payload(payload)
    assert parsed["arabic_logo"]["count"] == 1
    assert parsed["arabic_backdrop"]["url"].endswith("/ar-backdrop.jpg")
