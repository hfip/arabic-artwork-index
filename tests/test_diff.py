from arabic_artwork_index.diffing import (
    catalog_fingerprint,
    diff_catalogs,
    meaningful_change,
    merge_recent_updates,
)


def _title(**overrides):
    entry = {
        "id": "movie:itunes:1",
        "media_type": "movie",
        "title_ar": "كثيب",
        "title_en": "Dune",
        "year": 2021,
        "status": "pending_tmdb",
        "arabic_poster": {"url": "https://mzstatic/ar.jpg"},
        "arabic_logo": {"url": None},
        "arabic_backdrop": {"url": None},
        "tmdb": {"arabic_poster": {"count": 0}, "arabic_logo": {"count": 0}},
    }
    entry.update(overrides)
    return entry


def test_fingerprint_ignores_timestamps_and_detects_artwork_change():
    first = [_title(updated_at="2026-01-01T00:00:00Z")]
    second = [_title(updated_at="2026-12-26T00:00:00Z")]
    assert catalog_fingerprint(first) == catalog_fingerprint(second)
    changed = [_title(arabic_poster={"url": "https://mzstatic/ar-v2.jpg"})]
    assert catalog_fingerprint(first) != catalog_fingerprint(changed)
    assert meaningful_change(catalog_fingerprint(first), catalog_fingerprint(second)) is False
    assert meaningful_change(catalog_fingerprint(first), catalog_fingerprint(changed)) is True


def test_diff_detects_new_titles_and_new_arabic_artwork():
    previous = [_title()]
    current = [
        _title(arabic_logo={"url": "https://mzstatic/logo.png"}, status="external_available"),
        _title(id="movie:itunes:2", title_en="Dune Part Two", arabic_poster={"url": "https://mzstatic/d2.jpg"}),
    ]
    events = diff_catalogs(previous, current, generated_at="2026-12-26T12:00:00Z")
    types = {(event["type"], event["id"]) for event in events}
    assert ("arabic_logo_detected", "movie:itunes:1") in types
    assert ("status_changed", "movie:itunes:1") in types
    assert ("title_added", "movie:itunes:2") in types
    assert ("arabic_poster_detected", "movie:itunes:2") in types
    assert all(event["detected_at"] == "2026-12-26T12:00:00Z" for event in events)


def test_recent_updates_are_rolling_and_deduped():
    events = diff_catalogs([], [_title()], generated_at="2026-12-26T12:00:00Z")
    merged = merge_recent_updates(events, events, limit=2)
    assert len(merged) <= 2
