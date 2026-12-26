from arabic_artwork_index.gaps import build_gaps


def test_gap_detection_prioritizes_external_arabic_artwork():
    catalog = [
        {
            "id": "movie:tmdb:1",
            "tmdb_id": 1,
            "media_type": "movie",
            "title_en": "Complete Title",
            "popularity": 10,
            "tmdb": {
                "arabic_poster": {"available": True, "url": "p", "count": 1},
                "arabic_logo": {"available": True, "url": "l", "count": 1},
            },
            "external": {"arabic_poster": {"available": False}, "arabic_logo": {"available": False}},
            "sources": ["tmdb"],
        },
        {
            "id": "movie:tmdb:2",
            "tmdb_id": 2,
            "media_type": "movie",
            "title_en": "Missing With Apple Art",
            "popularity": 80,
            "tmdb_url": "https://www.themoviedb.org/movie/2",
            "tmdb": {
                "arabic_poster": {"available": False},
                "arabic_logo": {"available": False},
            },
            "external": {
                "arabic_poster": {"available": True, "url": "https://mzstatic/ar.jpg", "count": 1},
                "arabic_logo": {"available": False},
            },
            "sources": ["tmdb", "apple_itunes_sa"],
        },
        {
            "id": "movie:tmdb:3",
            "tmdb_id": 3,
            "media_type": "movie",
            "title_en": "Missing Everywhere",
            "popularity": 90,
            "tmdb": {
                "arabic_poster": {"available": False},
                "arabic_logo": {"available": True, "url": "l", "count": 1},
            },
            "external": {"arabic_poster": {"available": False}, "arabic_logo": {"available": False}},
            "sources": ["tmdb"],
        },
    ]
    gaps = build_gaps(catalog, tmdb_enabled=True)
    assert [gap["id"] for gap in gaps] == ["movie:tmdb:2", "movie:tmdb:3"]
    assert gaps[0]["external_arabic_artwork"] is True
    assert "poster" in gaps[0]["missing"]
    assert gaps[1]["missing"] == ["poster"]
    assert gaps[0]["priority"] > gaps[1]["priority"]


def test_public_mode_gaps_flag_external_artwork_pending_tmdb():
    catalog = [
        {
            "id": "movie:itunes:10",
            "media_type": "movie",
            "title_ar": "كثيب",
            "title_en": "Dune",
            "tmdb": {},
            "external": {
                "arabic_poster": {"available": True, "url": "https://mzstatic/ar.jpg", "count": 1},
                "arabic_logo": {"available": False},
            },
            "sources": ["apple_itunes_sa"],
        }
    ]
    gaps = build_gaps(catalog, tmdb_enabled=False)
    assert len(gaps) == 1
    assert gaps[0]["tmdb_checked"] is False
    assert gaps[0]["external_arabic_artwork"] is True
    assert "logo" in gaps[0]["missing"]
