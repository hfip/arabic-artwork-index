from __future__ import annotations

import html
import json
import re
from typing import Any
from urllib.parse import unquote, urlparse

from arabic_artwork_index.config import APPLE_TV_CHANNEL, APPLE_TV_HOME
from arabic_artwork_index.http_client import HttpClient
from arabic_artwork_index.textutil import (
    apple_template_url,
    contains_arabic,
    extract_year,
    looks_like_arabic_artwork,
)

CONTENT_LINK_RE = re.compile(
    r"https://tv\.apple\.com/sa/(movie|show)/([^\"'?]+)/(umc\.cmc\.[a-z0-9]+)",
    re.IGNORECASE,
)
OG_RE = re.compile(r'property="og:([^"]+)"\s+content="([^"]*)"', re.IGNORECASE)
TITLE_RE = re.compile(r"<title>([^<]+)</title>", re.IGNORECASE)
HTML_LANG_RE = re.compile(r'<html[^>]*lang="([^"]+)"', re.IGNORECASE)
JSON_SCRIPT_RE = re.compile(
    r'<script[^>]*type="application/json"[^>]*>(.*?)</script>',
    re.IGNORECASE | re.DOTALL,
)


class AppleTvClient:
    def __init__(self, http: HttpClient):
        self.http = http

    def discover(self, max_titles: int) -> list[dict[str, Any]]:
        found: dict[str, dict[str, Any]] = {}
        for url in (APPLE_TV_HOME, APPLE_TV_CHANNEL):
            try:
                page = self.http.get_text(url)
            except Exception:
                continue
            for item in parse_apple_tv_listing(page):
                found.setdefault(item["appletv_id"], item)
                if len(found) >= max_titles:
                    break
        # Prefer a mix of shows and movies so the public index is not movie-only.
        shows = [item for item in found.values() if item["media_type"] == "tv"]
        movies = [item for item in found.values() if item["media_type"] == "movie"]
        mixed: list[dict[str, Any]] = []
        while (shows or movies) and len(mixed) < max_titles:
            if shows:
                mixed.append(shows.pop(0))
            if movies and len(mixed) < max_titles:
                mixed.append(movies.pop(0))
        return mixed

    def fetch_title(self, item: dict[str, Any]) -> dict[str, Any]:
        arabic_url = _with_arabic_locale(item["apple_url"])
        arabic_page = self.http.get_text(arabic_url)
        parsed = parse_apple_tv_detail(arabic_page, item)
        english_url = arabic_url.replace("?l=ar", "").replace("&l=ar", "")
        try:
            english_page = self.http.get_text(english_url)
            english = parse_apple_tv_detail(english_page, item)
        except Exception:
            english = {}
        return merge_locale_artwork(parsed, english)


def parse_apple_tv_listing(page: str) -> list[dict[str, Any]]:
    results = []
    seen: set[str] = set()
    decoded = html.unescape(page)
    for media_kind, slug, apple_id in CONTENT_LINK_RE.findall(decoded):
        if apple_id in seen:
            continue
        seen.add(apple_id)
        media_type = "tv" if media_kind == "show" else "movie"
        title_guess = unquote(slug).replace("-", " ").strip()
        results.append(
            {
                "source": "apple_tv_sa",
                "appletv_id": apple_id,
                "media_type": media_type,
                "title": title_guess,
                "title_ar": title_guess if contains_arabic(title_guess) else None,
                "title_en": None if contains_arabic(title_guess) else title_guess,
                "apple_url": f"https://tv.apple.com/sa/{media_kind}/{slug}/{apple_id}?l=ar",
            }
        )
    return results


def parse_apple_tv_detail(page: str, seed: dict[str, Any] | None = None) -> dict[str, Any]:
    seed = seed or {}
    decoded = html.unescape(page)
    og = {key.lower(): html.unescape(value) for key, value in OG_RE.findall(decoded)}
    title_tag = TITLE_RE.search(decoded)
    raw_title = og.get("title") or (title_tag.group(1) if title_tag else seed.get("title") or "")
    title = _clean_apple_title(raw_title)
    description = og.get("description")
    lang = None
    lang_match = HTML_LANG_RE.search(decoded)
    if lang_match:
        lang = lang_match.group(1)

    hero = extract_hero_artwork(decoded)
    poster_template = hero.get("poster_template") or _first_template(decoded, "contentImageTall")
    backdrop_template = hero.get("backdrop_template") or _first_template(decoded, "contentImage") or og.get("image")
    logo_template = hero.get("logo_template") or _logo_template(decoded)
    if hero.get("title"):
        hero_title = _clean_apple_title(hero.get("title"))
        if contains_arabic(hero_title) or not title:
            title = hero_title
        elif not contains_arabic(title):
            title = hero_title or title

    poster_url = _materialize(poster_template, 2000, 3000, "jpg")
    logo_url = _materialize(logo_template, 1200, 400, "png")
    backdrop_url = _materialize(backdrop_template, 1920, 1080, "jpg")

    arabic_locale = (lang or "").lower().startswith("ar") or contains_arabic(title) or contains_arabic(description)
    return {
        **seed,
        "source": "apple_tv_sa",
        "title": title or seed.get("title"),
        "title_ar": title if contains_arabic(title) else seed.get("title_ar"),
        "title_en": seed.get("title_en") if contains_arabic(title) else (title or seed.get("title_en")),
        "summary": description,
        "year": extract_year(decoded) or seed.get("year"),
        "locale": lang,
        "poster_url": poster_url,
        "logo_url": logo_url,
        "backdrop_url": backdrop_url,
        "poster_template": poster_template,
        "logo_template": logo_template,
        "arabic_locale": arabic_locale,
        "arabic_poster": bool(poster_url) and looks_like_arabic_artwork(poster_url, title),
        "arabic_logo": bool(logo_url) and looks_like_arabic_artwork(logo_url, title),
    }


def merge_locale_artwork(arabic: dict[str, Any], english: dict[str, Any]) -> dict[str, Any]:
    merged = dict(arabic)
    ar_poster = arabic.get("poster_template") or arabic.get("poster_url")
    en_poster = english.get("poster_template") or english.get("poster_url")
    ar_logo = arabic.get("logo_template") or arabic.get("logo_url")
    en_logo = english.get("logo_template") or english.get("logo_url")
    poster_localized = bool(ar_poster) and bool(en_poster) and _asset_key(ar_poster) != _asset_key(en_poster)
    logo_localized = bool(ar_logo) and bool(en_logo) and _asset_key(ar_logo) != _asset_key(en_logo)
    title_localized = contains_arabic(arabic.get("title"))
    merged["arabic_poster"] = bool(arabic.get("poster_url")) and (
        poster_localized or title_localized or looks_like_arabic_artwork(arabic.get("poster_url"), arabic.get("title"))
    )
    merged["arabic_logo"] = bool(arabic.get("logo_url")) and (
        logo_localized or title_localized or looks_like_arabic_artwork(arabic.get("logo_url"), arabic.get("title"))
    )
    if english.get("title") and not merged.get("title_en"):
        merged["title_en"] = _clean_apple_title(english.get("title"))
    if arabic.get("title") and contains_arabic(arabic.get("title")):
        merged["title_ar"] = arabic.get("title")
    merged["poster_localized"] = poster_localized
    merged["logo_localized"] = logo_localized
    return merged


def extract_hero_artwork(page: str) -> dict[str, Any]:
    payload = _load_json_blob(page)
    if not payload:
        return {}
    hero = _find_hero(payload)
    if not hero:
        return {}
    artwork = hero.get("artwork") or {}
    tall = artwork.get("tall") or artwork.get("portrait") or {}
    wide = artwork.get("wide") or artwork.get("fullScreenBackground") or {}
    logo = hero.get("contentLogo") or {}
    return {
        "title": hero.get("title"),
        "poster_template": tall.get("template") or tall.get("url"),
        "backdrop_template": wide.get("template") or wide.get("url"),
        "logo_template": logo.get("template") or logo.get("url"),
    }


def _load_json_blob(page: str) -> Any:
    match = JSON_SCRIPT_RE.search(page)
    if not match:
        return None
    try:
        return json.loads(match.group(1))
    except json.JSONDecodeError:
        return None


def _find_hero(obj: Any) -> dict[str, Any] | None:
    if isinstance(obj, dict):
        if obj.get("title") and (obj.get("artwork") or obj.get("contentLogo")):
            return obj
        for value in obj.values():
            found = _find_hero(value)
            if found:
                return found
    elif isinstance(obj, list):
        for value in obj:
            found = _find_hero(value)
            if found:
                return found
    return None


def _with_arabic_locale(url: str) -> str:
    if "l=ar" in url:
        return url
    return url + ("&l=ar" if "?" in url else "?l=ar")


def _clean_apple_title(value: str | None) -> str:
    if not value:
        return ""
    text = html.unescape(value)
    text = text.replace("\u200f", "").replace("\u200e", "").replace("\u202b", "").replace("\u202c", "")
    text = re.sub(r"^مشاهدة\s+", "", text)
    text = re.sub(r"^Watch\s+", "", text, flags=re.I)
    text = re.sub(r"\s*[-–]\s*Apple\s*TV.*$", "", text, flags=re.I)
    return " ".join(text.split())


def _first_template(page: str, key: str) -> str | None:
    pattern = re.compile(
        rf'"{key}"\s*:\s*\{{.*?"(?:template|url)"\s*:\s*"(https:[^"]+)"',
        re.IGNORECASE | re.DOTALL,
    )
    match = pattern.search(page)
    return match.group(1) if match else None


def _logo_template(page: str) -> str | None:
    match = re.search(
        r'"contentLogo"\s*:\s*\{[^{}]*?"(?:template|url)"\s*:\s*"(https:[^"]+)"',
        page,
    )
    if match:
        return match.group(1)
    match = re.search(
        r'"\$kind"\s*:\s*"Logo".{0,400}?"template"\s*:\s*"(https:[^"]+)"',
        page,
        re.DOTALL,
    )
    return match.group(1) if match else None


def _materialize(template: str | None, width: int, height: int, fmt: str) -> str | None:
    if not template:
        return None
    if "{w}" in template:
        return apple_template_url(template, width, height, fmt)
    return template


def _asset_key(url: str | None) -> str:
    if not url:
        return ""
    path = urlparse(url.split("?", 1)[0]).path
    parts = [p for p in path.split("/") if p]
    if not parts:
        return path
    last = parts[-1]
    if "{w}" in last or re.search(r"\d+x\d+", last):
        return parts[-2] if len(parts) >= 2 else last
    return last
