from __future__ import annotations

from typing import Any

from arabic_artwork_index.appletv import AppleTvClient
from arabic_artwork_index.classify import classify_title
from arabic_artwork_index.config import Settings
from arabic_artwork_index.diffing import (
    catalog_fingerprint,
    diff_catalogs,
    meaningful_change,
    merge_recent_updates,
)
from arabic_artwork_index.gaps import build_gaps
from arabic_artwork_index.http_client import HttpClient
from arabic_artwork_index.itunes import ItunesClient
from arabic_artwork_index.outputs import build_stats, load_json, write_outputs
from arabic_artwork_index.state import is_fresh, load_state, save_state
from arabic_artwork_index.textutil import contains_arabic, utc_now_iso
from arabic_artwork_index.tmdb import TmdbClient


class Scanner:
    def __init__(self, settings: Settings, http: HttpClient | None = None):
        self.settings = settings
        self.http = http or HttpClient(pause=settings.request_pause)
        self.itunes = ItunesClient(self.http)
        self.appletv = AppleTvClient(self.http)
        self.tmdb = TmdbClient(settings.tmdb_api_key, self.http) if settings.tmdb_enabled else None

    def run(self) -> dict[str, Any]:
        previous_catalog_payload = load_json(self.settings.data_dir / "catalog.json", {"titles": []})
        previous_updates_payload = load_json(self.settings.data_dir / "recent_updates.json", {"updates": []})
        previous_catalog = previous_catalog_payload.get("titles") or []
        state = load_state(self.settings.state_path)

        seeds = self._collect_seeds()
        catalog: list[dict[str, Any]] = []
        scanned_state = dict(state.get("titles") or {})

        for seed in seeds:
            cache_key = seed.get("cache_key")
            cached = scanned_state.get(cache_key) if cache_key else None
            if cached and is_fresh(cached, self.settings.refresh_hours) and cached.get("entry"):
                catalog.append(cached["entry"])
                continue
            try:
                entry = self._enrich(seed)
            except Exception as exc:
                entry = self._fallback_entry(seed, str(exc))
            catalog.append(entry)
            if cache_key:
                scanned_state[cache_key] = {"scanned_at": utc_now_iso(), "entry": entry}

        catalog = _dedupe_catalog(catalog)
        catalog.sort(key=lambda item: (-(item.get("popularity") or 0), item.get("title_en") or item.get("title_ar") or ""))

        tmdb_enabled = self.settings.tmdb_enabled
        gaps = build_gaps(catalog, tmdb_enabled=tmdb_enabled)
        fingerprint = catalog_fingerprint(catalog)
        changed = meaningful_change(state.get("fingerprint"), fingerprint) or not previous_catalog
        new_events = diff_catalogs(previous_catalog, catalog) if changed else []
        recent = merge_recent_updates(previous_updates_payload.get("updates") or [], new_events)
        sources = ["apple_itunes_sa", "apple_tv_sa"]
        if tmdb_enabled:
            sources.insert(0, "tmdb")
        stats = build_stats(catalog, gaps, tmdb_enabled=tmdb_enabled, sources=sources)

        write_outputs(
            data_dir=self.settings.data_dir,
            docs_data_dir=self.settings.docs_data_dir,
            catalog=catalog,
            gaps=gaps,
            recent_updates=recent,
            stats=stats,
        )
        save_state(
            self.settings.state_path,
            {
                "fingerprint": fingerprint,
                "last_run": utc_now_iso(),
                "tmdb_enabled": tmdb_enabled,
                "titles": scanned_state,
            },
        )
        return {
            "changed": changed,
            "stats": stats,
            "titles": len(catalog),
            "gaps": len(gaps),
            "events": len(new_events),
        }

    def _collect_seeds(self) -> list[dict[str, Any]]:
        max_titles = self.settings.max_titles
        seeds: list[dict[str, Any]] = []
        apple_tv_budget = max(12, max_titles // 3)
        itunes_budget = max(12, max_titles - apple_tv_budget if not self.tmdb else max_titles // 2)
        tmdb_budget = 0 if not self.tmdb else max(12, max_titles // 3)

        itunes_items = self.itunes.discover(max(itunes_budget * 2, 100))
        # Keep Arabic-artwork titles first so the public seed highlights official Arabic posters.
        itunes_items.sort(key=lambda item: (not item.get("arabic_artwork"), item.get("title") or ""))
        itunes_items = itunes_items[:itunes_budget]
        for item in itunes_items:
            seeds.append({**item, "cache_key": f"itunes:{item['itunes_id']}"})

        apple_tv_items = self.appletv.discover(apple_tv_budget)
        for item in apple_tv_items:
            seeds.append({**item, "cache_key": f"appletv:{item['appletv_id']}"})

        if self.tmdb:
            for item in self.tmdb.discover_titles(tmdb_budget):
                seeds.append({**item, "cache_key": f"tmdb:{item['media_type']}:{item['tmdb_id']}"})

        # Keep a stable unique seed list, preferring TMDB ids then Apple ids.
        unique: list[dict[str, Any]] = []
        seen: set[str] = set()
        for seed in seeds:
            key = seed.get("cache_key")
            if not key or key in seen:
                continue
            seen.add(key)
            unique.append(seed)
            if len(unique) >= max_titles:
                break
        return unique

    def _enrich(self, seed: dict[str, Any]) -> dict[str, Any]:
        external = self._external_artwork(seed)
        tmdb_info = None
        if self.tmdb:
            tmdb_info = self._resolve_tmdb(seed, external)
        return build_catalog_entry(seed, external, tmdb_info, tmdb_enabled=self.settings.tmdb_enabled)

    def _external_artwork(self, seed: dict[str, Any]) -> dict[str, Any]:
        source = seed.get("source")
        if source == "apple_tv_sa" or seed.get("appletv_id"):
            details = self.appletv.fetch_title(seed)
            poster = _external_image(
                details.get("poster_url") if details.get("arabic_poster") else None,
                source="apple_tv_sa",
                width=2000,
                height=3000,
            )
            logo = _external_image(
                details.get("logo_url") if details.get("arabic_logo") else None,
                source="apple_tv_sa",
                width=1200,
                height=400,
            )
            backdrop = _external_image(details.get("backdrop_url"), source="apple_tv_sa", width=1920, height=1080)
            return {
                "title_ar": details.get("title_ar"),
                "title_en": details.get("title_en"),
                "year": details.get("year") or seed.get("year"),
                "apple_url": details.get("apple_url") or seed.get("apple_url"),
                "arabic_poster": poster,
                "arabic_logo": logo,
                "arabic_backdrop": backdrop,
                "sources": ["apple_tv_sa"],
                "raw_artwork_url": details.get("poster_url"),
                "raw_logo_url": details.get("logo_url"),
            }

        itunes_item = seed
        if seed.get("itunes_id") and not seed.get("artwork_url"):
            looked = self.itunes.lookup(seed["itunes_id"])
            if looked:
                itunes_item = looked
        poster_url = itunes_item.get("artwork_url") if itunes_item.get("arabic_artwork") else None
        poster = _external_image(
            poster_url,
            source="apple_itunes_sa",
            width=itunes_item.get("width"),
            height=itunes_item.get("height"),
        )
        return {
            "title_ar": itunes_item.get("title_ar"),
            "title_en": itunes_item.get("title_en") or itunes_item.get("title"),
            "year": itunes_item.get("year"),
            "apple_url": itunes_item.get("apple_url"),
            "itunes_id": itunes_item.get("itunes_id"),
            "arabic_poster": poster,
            "arabic_logo": _external_image(None, source="apple_itunes_sa"),
            "arabic_backdrop": _external_image(None, source="apple_itunes_sa"),
            "sources": ["apple_itunes_sa"],
            "raw_artwork_url": itunes_item.get("artwork_url"),
            "raw_logo_url": None,
        }

    def _resolve_tmdb(self, seed: dict[str, Any], external: dict[str, Any]) -> dict[str, Any] | None:
        assert self.tmdb is not None
        if seed.get("tmdb_id"):
            return self.tmdb.fetch_artwork(seed.get("media_type") or "movie", int(seed["tmdb_id"]))
        query = {
            "title_ar": external.get("title_ar") or seed.get("title_ar"),
            "title_en": external.get("title_en") or seed.get("title_en") or seed.get("title"),
            "title": seed.get("title"),
            "year": external.get("year") or seed.get("year"),
            "media_type": seed.get("media_type") or "movie",
        }
        matched = self.tmdb.match_external(query)
        if not matched:
            # Cross-search iTunes title against TMDB using English store title.
            return None
        artwork = self.tmdb.fetch_artwork(matched["media_type"], int(matched["tmdb_id"]))
        # If TMDB has no Arabic title, keep Apple Arabic title.
        if not contains_arabic(artwork.get("title_ar")) and query.get("title_ar"):
            artwork["title_ar"] = query["title_ar"]
        return artwork

    def _fallback_entry(self, seed: dict[str, Any], error: str) -> dict[str, Any]:
        entry = build_catalog_entry(seed, {}, None, tmdb_enabled=self.settings.tmdb_enabled)
        entry["scan_error"] = error
        return entry


def build_catalog_entry(
    seed: dict[str, Any],
    external: dict[str, Any],
    tmdb_info: dict[str, Any] | None,
    tmdb_enabled: bool,
) -> dict[str, Any]:
    tmdb_info = tmdb_info or {}
    media_type = tmdb_info.get("media_type") or seed.get("media_type") or "movie"
    tmdb_id = tmdb_info.get("tmdb_id") or seed.get("tmdb_id")
    itunes_id = external.get("itunes_id") or seed.get("itunes_id")
    appletv_id = seed.get("appletv_id")
    title_ar = tmdb_info.get("title_ar") or external.get("title_ar") or seed.get("title_ar")
    title_en = tmdb_info.get("title_en") or external.get("title_en") or seed.get("title_en") or seed.get("title")
    if title_ar and not contains_arabic(title_ar) and contains_arabic(title_en or ""):
        title_ar, title_en = title_en, title_ar

    tmdb_poster = tmdb_info.get("arabic_poster") or _empty_art("tmdb")
    tmdb_logo = tmdb_info.get("arabic_logo") or _empty_art("tmdb")
    tmdb_backdrop = tmdb_info.get("arabic_backdrop") or _empty_art("tmdb")
    ext_poster = external.get("arabic_poster") or _empty_art(external.get("sources", ["external"])[0] if external.get("sources") else "external")
    ext_logo = external.get("arabic_logo") or _empty_art("external")
    ext_backdrop = external.get("arabic_backdrop") or _empty_art("external")

    display_poster = tmdb_poster if tmdb_poster.get("available") else ext_poster
    display_logo = tmdb_logo if tmdb_logo.get("available") else ext_logo
    display_backdrop = tmdb_backdrop if tmdb_backdrop.get("available") else ext_backdrop

    sources = []
    if tmdb_id:
        sources.append("tmdb")
    sources.extend(external.get("sources") or ([] if not seed.get("source") else [seed.get("source")]))
    sources = list(dict.fromkeys([s for s in sources if s]))

    entry_id = (
        f"{media_type}:tmdb:{tmdb_id}"
        if tmdb_id
        else f"{media_type}:itunes:{itunes_id}"
        if itunes_id
        else f"{media_type}:appletv:{appletv_id}"
    )
    entry = {
        "id": entry_id,
        "media_type": media_type,
        "tmdb_id": tmdb_id,
        "itunes_id": itunes_id,
        "appletv_id": appletv_id,
        "title_ar": title_ar,
        "title_en": title_en,
        "year": tmdb_info.get("year") or external.get("year") or seed.get("year"),
        "popularity": tmdb_info.get("popularity") or seed.get("popularity") or 0,
        "tmdb_url": tmdb_info.get("tmdb_url"),
        "tmdb_images_url": tmdb_info.get("tmdb_images_url"),
        "tmdb_upload_url": tmdb_info.get("tmdb_upload_url"),
        "tmdb_logo_images_url": tmdb_info.get("tmdb_logo_images_url"),
        "apple_url": external.get("apple_url") or seed.get("apple_url"),
        "sources": sources,
        "tmdb": {
            "arabic_poster": tmdb_poster,
            "arabic_logo": tmdb_logo,
            "arabic_backdrop": tmdb_backdrop,
        },
        "external": {
            "arabic_poster": ext_poster,
            "arabic_logo": ext_logo,
            "arabic_backdrop": ext_backdrop,
            "raw_artwork_url": external.get("raw_artwork_url"),
            "raw_logo_url": external.get("raw_logo_url"),
        },
        "arabic_poster": display_poster,
        "arabic_logo": display_logo,
        "arabic_backdrop": display_backdrop,
        "display_poster_url": display_poster.get("url") or external.get("raw_artwork_url"),
        "display_logo_url": display_logo.get("url") or external.get("raw_logo_url"),
        "updated_at": utc_now_iso(),
    }
    entry["status"] = classify_title(entry, tmdb_enabled=tmdb_enabled)
    entry["status_ar"] = {
        "complete": "مكتمل",
        "missing_tmdb": "ناقص على TMDB",
        "external_available": "متوفر بمصدر خارجي",
        "pending_tmdb": "بانتظار TMDB",
        "no_arabic_artwork": "بدون عمل فني عربي",
    }.get(entry["status"], entry["status"])
    return entry


def _external_image(url: str | None, source: str, width: int | None = None, height: int | None = None) -> dict[str, Any]:
    return {
        "available": bool(url),
        "count": 1 if url else 0,
        "width": width,
        "height": height,
        "vote_average": None,
        "url": url,
        "source": source,
        "language": "ar" if url else None,
    }


def _empty_art(source: str) -> dict[str, Any]:
    return _external_image(None, source=source)


def _dedupe_catalog(catalog: list[dict[str, Any]]) -> list[dict[str, Any]]:
    by_id: dict[str, dict[str, Any]] = {}
    for entry in catalog:
        current = by_id.get(entry["id"])
        if not current:
            by_id[entry["id"]] = entry
            continue
        # Prefer the richer record.
        if (entry.get("tmdb_id") and not current.get("tmdb_id")) or (
            (entry.get("arabic_poster") or {}).get("available")
            and not (current.get("arabic_poster") or {}).get("available")
        ):
            by_id[entry["id"]] = entry
    # Secondary merge: same TMDB id from different seeds.
    merged: dict[str, dict[str, Any]] = {}
    tmdb_index: dict[tuple, str] = {}
    for entry in by_id.values():
        key = (entry.get("media_type"), entry.get("tmdb_id"))
        if entry.get("tmdb_id") and key in tmdb_index:
            existing = merged[tmdb_index[key]]
            merged[tmdb_index[key]] = _merge_entries(existing, entry)
        else:
            merged[entry["id"]] = entry
            if entry.get("tmdb_id"):
                tmdb_index[key] = entry["id"]
    return list(merged.values())


def _merge_entries(left: dict[str, Any], right: dict[str, Any]) -> dict[str, Any]:
    merged = dict(left)
    for field in ("itunes_id", "appletv_id", "apple_url", "title_ar", "title_en", "year"):
        if not merged.get(field) and right.get(field):
            merged[field] = right[field]
    merged["sources"] = list(dict.fromkeys((left.get("sources") or []) + (right.get("sources") or [])))
    for bucket in ("tmdb", "external"):
        merged[bucket] = dict(left.get(bucket) or {})
        for kind in ("arabic_poster", "arabic_logo", "arabic_backdrop"):
            if not ((merged[bucket].get(kind) or {}).get("available")) and ((right.get(bucket) or {}).get(kind) or {}).get("available"):
                merged[bucket][kind] = right[bucket][kind]
    for kind in ("arabic_poster", "arabic_logo", "arabic_backdrop"):
        if not ((merged.get(kind) or {}).get("available")) and ((right.get(kind) or {}).get("available")):
            merged[kind] = right[kind]
    return merged
