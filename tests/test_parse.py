import json
from pathlib import Path

from arabic_artwork_index.appletv import merge_locale_artwork, parse_apple_tv_detail, parse_apple_tv_listing
from arabic_artwork_index.http_client import HttpClient
from arabic_artwork_index.itunes import parse_itunes_rss, parse_itunes_search
from arabic_artwork_index.matching import best_match
from arabic_artwork_index.textutil import looks_like_arabic_artwork, looks_like_english_artwork

FIXTURES = Path(__file__).parent / "fixtures"


def test_parse_itunes_rss_detects_arabic_and_english_artwork():
    payload = json.loads((FIXTURES / "itunes_rss.json").read_text(encoding="utf-8"))
    items = parse_itunes_rss(payload)
    assert len(items) == 2
    dune = items[0]
    home = items[1]
    assert dune["itunes_id"] == 1743178051
    assert dune["arabic_artwork"] is True
    assert "2000x3000" in dune["artwork_url"]
    assert home["arabic_artwork"] is False
    assert looks_like_english_artwork(home["artwork_preview_url"])


def test_parse_itunes_lookup_arabic_title():
    payload = json.loads((FIXTURES / "itunes_lookup.json").read_text(encoding="utf-8"))
    items = parse_itunes_search(payload, media_type="movie")
    assert items[0]["title_ar"] == "كلايفيس"
    assert items[0]["arabic_artwork"] is True
    assert items[0]["year"] == 2026


def test_parse_apple_tv_listing_and_localized_artwork():
    listing = parse_apple_tv_listing((FIXTURES / "appletv_listing.html").read_text(encoding="utf-8"))
    assert {item["media_type"] for item in listing} == {"tv", "movie"}
    arabic = parse_apple_tv_detail((FIXTURES / "appletv_detail_ar.html").read_text(encoding="utf-8"))
    english = parse_apple_tv_detail((FIXTURES / "appletv_detail_en.html").read_text(encoding="utf-8"))
    merged = merge_locale_artwork(arabic, english)
    assert merged["title_ar"]
    assert merged["arabic_poster"] is True
    assert merged["arabic_logo"] is True
    assert merged["poster_localized"] is True
    assert "poster-ar" in (merged["poster_url"] or "")


def test_artwork_filename_markers_do_not_false_positive_on_artwork_or_qatar():
    assert looks_like_arabic_artwork("https://cdn/QATAR_WW_ARTWORK_EN_2000x3000.jpg") is False
    assert looks_like_arabic_artwork("https://cdn/Hunger_Games_AppleTV_AR_2x3.jpg") is True
    assert looks_like_arabic_artwork("https://cdn/Clayface_STD_PREM_V_KA_TT_2000x3000_300dpi_AR.jpg") is True


def test_best_match_prefers_same_year_and_title():
    query = {"title_en": "Dune Part Two", "year": 2024, "media_type": "movie"}
    candidates = [
        {"title": "Dune", "year": 2021, "media_type": "movie", "tmdb_id": 1},
        {"title": "Dune: Part Two", "year": 2024, "media_type": "movie", "tmdb_id": 2},
    ]
    matched = best_match(query, candidates)
    assert matched["tmdb_id"] == 2


class _FakeResponse:
    def __init__(self, status, body, headers=None):
        self.status = status
        self._body = body
        self.headers = headers or {}

    def read(self):
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def test_http_client_honors_retry_after_on_429():
    calls = {"n": 0}
    sleeps = []

    def opener(request, timeout=30):
        calls["n"] += 1
        if calls["n"] == 1:
            import urllib.error

            raise urllib.error.HTTPError(
                request.full_url,
                429,
                "Too Many",
                hdrs={"Retry-After": "1.5"},
                fp=None,
            )
        return _FakeResponse(200, b'{"ok": true}')

    client = HttpClient(pause=0, opener=opener, sleeper=sleeps.append, max_retries=3)
    payload = client.get_json("https://example.test/images")
    assert payload == {"ok": True}
    assert calls["n"] == 2
    assert 1.5 in sleeps
