from __future__ import annotations

from typing import Any

from arabic_artwork_index.classify import summarize_tmdb_images
from arabic_artwork_index.config import TMDB_SITE
from arabic_artwork_index.http_client import HttpClient, encode_query
from arabic_artwork_index.matching import best_match
from arabic_artwork_index.textutil import extract_year


class TmdbClient:
    BASE = "https://api.themoviedb.org/3"

    def __init__(self, api_key: str, http: HttpClient):
        self.api_key = api_key
        self.http = http

    def _get(self, path: str, **params: Any) -> Any:
        params = {"api_key": self.api_key, **params}
        return self.http.get_json(encode_query(f"{self.BASE}{path}", params))

    def discover_titles(self, max_titles: int) -> list[dict[str, Any]]:
        collected: list[dict[str, Any]] = []
        seen: set[tuple[str, int]] = set()
        endpoints = [
            ("/trending/movie/week", "movie"),
            ("/trending/tv/week", "tv"),
            ("/movie/popular", "movie"),
            ("/tv/popular", "tv"),
            ("/movie/now_playing", "movie"),
            ("/tv/on_the_air", "tv"),
            ("/movie/upcoming", "movie"),
        ]
        for path, media_type in endpoints:
            page = 1
            while len(collected) < max_titles and page <= 3:
                payload = self._get(path, language="ar-SA", page=page)
                results = payload.get("results") or []
                if not results:
                    break
                for item in results:
                    tmdb_id = item.get("id")
                    if not tmdb_id:
                        continue
                    key = (media_type, int(tmdb_id))
                    if key in seen:
                        continue
                    seen.add(key)
                    collected.append(self._normalize_list_item(item, media_type))
                    if len(collected) >= max_titles:
                        break
                page += 1
        return collected[:max_titles]

    def search(self, title: str, media_type: str, year: int | None = None) -> list[dict[str, Any]]:
        path = "/search/movie" if media_type == "movie" else "/search/tv"
        params: dict[str, Any] = {"query": title, "language": "ar-SA", "include_adult": "false"}
        if year and media_type == "movie":
            params["year"] = year
        if year and media_type == "tv":
            params["first_air_date_year"] = year
        payload = self._get(path, **params)
        results = []
        for item in payload.get("results") or []:
            results.append(self._normalize_list_item(item, media_type))
        if not results and year:
            payload = self._get(path, query=title, language="ar-SA", include_adult="false")
            for item in payload.get("results") or []:
                results.append(self._normalize_list_item(item, media_type))
        return results

    def match_external(self, external: dict[str, Any]) -> dict[str, Any] | None:
        media_type = external.get("media_type") or "movie"
        queries = [external.get("title_en"), external.get("title_ar"), external.get("title")]
        candidates: list[dict[str, Any]] = []
        seen: set[int] = set()
        for query in queries:
            if not query:
                continue
            for item in self.search(str(query), media_type, external.get("year")):
                tmdb_id = item.get("tmdb_id")
                if tmdb_id in seen:
                    continue
                seen.add(tmdb_id)
                candidates.append(item)
        return best_match(external, candidates)

    def fetch_artwork(self, media_type: str, tmdb_id: int) -> dict[str, Any]:
        details = self._get(
            f"/{media_type}/{tmdb_id}",
            language="ar-SA",
        )
        english = self._get(
            f"/{media_type}/{tmdb_id}",
            language="en-US",
        )
        images = self._get(
            f"/{media_type}/{tmdb_id}/images",
            include_image_language="ar,en,null",
        )
        title_ar = details.get("title") or details.get("name")
        title_en = english.get("title") or english.get("name") or details.get("original_title") or details.get("original_name")
        date = details.get("release_date") or details.get("first_air_date") or english.get("release_date") or english.get("first_air_date")
        posters = summarize_tmdb_images(images.get("posters") or [])
        logos = summarize_tmdb_images(images.get("logos") or [])
        backdrops = summarize_tmdb_images(images.get("backdrops") or [])
        kind_path = "movie" if media_type == "movie" else "tv"
        return {
            "tmdb_id": tmdb_id,
            "media_type": media_type,
            "title_ar": title_ar,
            "title_en": title_en,
            "year": extract_year(date),
            "popularity": details.get("popularity") or english.get("popularity"),
            "tmdb_url": f"{TMDB_SITE}/{kind_path}/{tmdb_id}",
            "tmdb_images_url": f"{TMDB_SITE}/{kind_path}/{tmdb_id}/images/posters",
            "tmdb_upload_url": f"{TMDB_SITE}/{kind_path}/{tmdb_id}/images/posters",
            "tmdb_logo_images_url": f"{TMDB_SITE}/{kind_path}/{tmdb_id}/images/logos",
            "arabic_poster": posters,
            "arabic_logo": logos,
            "arabic_backdrop": backdrops,
        }

    def _normalize_list_item(self, item: dict[str, Any], media_type: str) -> dict[str, Any]:
        title_ar = item.get("title") or item.get("name")
        title_en = item.get("original_title") or item.get("original_name") or title_ar
        date = item.get("release_date") or item.get("first_air_date")
        return {
            "tmdb_id": item.get("id"),
            "media_type": media_type,
            "title_ar": title_ar,
            "title_en": title_en,
            "title": title_ar or title_en,
            "year": extract_year(date),
            "popularity": item.get("popularity"),
            "release_date": item.get("release_date"),
            "first_air_date": item.get("first_air_date"),
        }


def parse_tmdb_images_payload(payload: dict[str, Any]) -> dict[str, Any]:
    return {
        "arabic_poster": summarize_tmdb_images(payload.get("posters") or []),
        "arabic_logo": summarize_tmdb_images(payload.get("logos") or []),
        "arabic_backdrop": summarize_tmdb_images(payload.get("backdrops") or []),
    }
