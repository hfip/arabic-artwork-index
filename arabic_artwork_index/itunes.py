from __future__ import annotations

from typing import Any
from urllib.parse import quote

from arabic_artwork_index.config import (
    APPLE_COUNTRY,
    APPLE_LANG,
    ITUNES_LOOKUP,
    ITUNES_MOVIE_GENRES,
    ITUNES_RSS_TOP_MOVIES,
    ITUNES_SEARCH,
)
from arabic_artwork_index.http_client import HttpClient, encode_query
from arabic_artwork_index.textutil import (
    contains_arabic,
    extract_year,
    looks_like_arabic_artwork,
    parse_dimensions,
    upgrade_itunes_artwork,
)


class ItunesClient:
    def __init__(self, http: HttpClient):
        self.http = http

    def discover(self, max_titles: int) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        seen: set[str] = set()
        feeds = [ITUNES_RSS_TOP_MOVIES.format(limit=100)]
        for genre in ITUNES_MOVIE_GENRES:
            feeds.append(
                f"https://itunes.apple.com/sa/rss/topmovies/limit=50/genre={genre}/explicit=true/json"
            )
        for feed in feeds:
            try:
                payload = self.http.get_json(feed)
            except Exception:
                continue
            for entry in parse_itunes_rss(payload):
                key = str(entry.get("itunes_id"))
                if not key or key in seen:
                    continue
                seen.add(key)
                items.append(entry)
                if len(items) >= max_titles:
                    return items
        return items

    def search(self, term: str, media_type: str = "movie", limit: int = 10) -> list[dict[str, Any]]:
        # Apple's media=movie filter currently returns empty sets in some regions,
        # so fall back to media=all and keep feature movies / TV seasons.
        attempts = []
        if media_type == "tv":
            attempts.extend(
                [
                    {"term": term, "country": APPLE_COUNTRY, "media": "tvShow", "entity": "tvSeason", "limit": limit, "lang": APPLE_LANG},
                    {"term": term, "country": APPLE_COUNTRY, "media": "all", "limit": limit, "lang": APPLE_LANG},
                ]
            )
        else:
            attempts.extend(
                [
                    {"term": term, "country": APPLE_COUNTRY, "media": "movie", "entity": "movie", "limit": limit, "lang": APPLE_LANG},
                    {"term": term, "country": APPLE_COUNTRY, "media": "all", "limit": max(limit * 2, 20), "lang": APPLE_LANG},
                ]
            )
        collected: list[dict[str, Any]] = []
        seen: set[int] = set()
        for params in attempts:
            payload = self.http.get_json(encode_query(ITUNES_SEARCH, params))
            for item in parse_itunes_search(payload, media_type=media_type):
                itunes_id = item.get("itunes_id")
                if itunes_id in seen:
                    continue
                seen.add(itunes_id)
                collected.append(item)
            if collected:
                break
        return collected[:limit]

    def lookup(self, itunes_id: int | str) -> dict[str, Any] | None:
        payload = self.http.get_json(
            encode_query(
                ITUNES_LOOKUP,
                {"id": itunes_id, "country": APPLE_COUNTRY, "lang": APPLE_LANG},
            )
        )
        parsed = parse_itunes_search(payload)
        return parsed[0] if parsed else None


def parse_itunes_rss(payload: dict[str, Any]) -> list[dict[str, Any]]:
    entries = ((payload or {}).get("feed") or {}).get("entry") or []
    if isinstance(entries, dict):
        entries = [entries]
    results = []
    for entry in entries:
        parsed = parse_itunes_rss_entry(entry)
        if parsed:
            results.append(parsed)
    return results


def parse_itunes_rss_entry(entry: dict[str, Any]) -> dict[str, Any] | None:
    itunes_id = ((entry.get("id") or {}).get("attributes") or {}).get("im:id")
    title = ((entry.get("im:name") or {}).get("label")) or ((entry.get("title") or {}).get("label"))
    if not itunes_id or not title:
        return None
    images = entry.get("im:image") or []
    artwork = images[-1].get("label") if images else None
    release = ((entry.get("im:releaseDate") or {}).get("attributes") or {}).get("label") or (
        (entry.get("im:releaseDate") or {}).get("label")
    )
    link = None
    for item in entry.get("link") or []:
        href = ((item.get("attributes") or {}).get("href"))
        if href and "itunes.apple.com" in href:
            link = href
            break
    return _itunes_record(
        itunes_id=int(itunes_id),
        title=title,
        artwork=artwork,
        release=release,
        url=link,
        summary=((entry.get("summary") or {}).get("label")),
        kind="feature-movie",
    )


def parse_itunes_search(payload: dict[str, Any], media_type: str | None = None) -> list[dict[str, Any]]:
    results = []
    for item in (payload or {}).get("results") or []:
        kind = (item.get("kind") or item.get("wrapperType") or "").lower()
        if kind in {"podcast", "song", "music-video", "software", "ebook"}:
            continue
        if media_type == "movie" and kind not in {"feature-movie", "movie", ""}:
            if "movie" not in kind:
                continue
        if media_type == "tv" and "tv" not in kind and kind not in {"tv-season", "tvseason"}:
            continue
        itunes_id = item.get("trackId") or item.get("collectionId")
        title = item.get("trackName") or item.get("collectionName")
        if not itunes_id or not title:
            continue
        results.append(
            _itunes_record(
                itunes_id=int(itunes_id),
                title=title,
                artwork=item.get("artworkUrl100") or item.get("artworkUrl60"),
                release=item.get("releaseDate"),
                url=item.get("trackViewUrl") or item.get("collectionViewUrl"),
                summary=item.get("longDescription") or item.get("shortDescription"),
                kind=kind or "feature-movie",
                collection_name=item.get("collectionName"),
            )
        )
    return results


def _itunes_record(
    *,
    itunes_id: int,
    title: str,
    artwork: str | None,
    release: str | None,
    url: str | None,
    summary: str | None,
    kind: str,
    collection_name: str | None = None,
) -> dict[str, Any]:
    hi_res = upgrade_itunes_artwork(artwork)
    width, height = parse_dimensions(hi_res or artwork, (2000, 3000) if hi_res else (None, None))
    arabic = looks_like_arabic_artwork(artwork, title) or looks_like_arabic_artwork(hi_res, title)
    media_type = "tv" if "tv" in (kind or "") else "movie"
    title_ar = title if contains_arabic(title) else None
    title_en = None if title_ar else title
    return {
        "source": "apple_itunes_sa",
        "itunes_id": itunes_id,
        "media_type": media_type,
        "title": title,
        "title_ar": title_ar,
        "title_en": title_en,
        "year": extract_year(release) or extract_year(title),
        "release_date": release,
        "apple_url": url or f"https://itunes.apple.com/sa/movie/id{itunes_id}",
        "summary": summary,
        "artwork_url": hi_res or artwork,
        "artwork_preview_url": artwork,
        "width": width,
        "height": height,
        "arabic_artwork": arabic,
        "kind": kind,
        "collection_name": collection_name,
        "search_hint": quote(title),
    }
