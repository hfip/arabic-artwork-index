from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
DOCS_DATA_DIR = ROOT / "docs" / "data"
STATE_PATH = DATA_DIR / "state.json"

TMDB_IMAGE_BASE = "https://image.tmdb.org/t/p"
TMDB_SITE = "https://www.themoviedb.org"
ITUNES_SEARCH = "https://itunes.apple.com/search"
ITUNES_LOOKUP = "https://itunes.apple.com/lookup"
ITUNES_RSS_TOP_MOVIES = "https://itunes.apple.com/sa/rss/topmovies/limit={limit}/explicit=true/json"
APPLE_TV_HOME = "https://tv.apple.com/sa?l=ar"
APPLE_TV_CHANNEL = "https://tv.apple.com/sa/channel/tvs.sbd.4000?l=ar"

APPLE_COUNTRY = "sa"
APPLE_LANG = "ar_sa"
USER_AGENT = (
    "arabic-artwork-index/1.0 "
    "(+https://github.com/hfip/arabic-artwork-index; Arabic artwork catalog)"
)

# iTunes movie genre ids used to widen the Saudi chart beyond the overall top list.
ITUNES_MOVIE_GENRES = (
    4401,  # Action & Adventure
    4402,  # Classics? actually Documentary is 4405; 4402 is Anime? keep common film genres
    4403,  # Kids & Family
    4404,  # Comedy
    4406,  # Drama? verify at runtime; empty feeds are skipped
    4407,
    4408,
    4409,
    4410,
    4413,
    4414,
    4416,
)


@dataclass(frozen=True)
class Settings:
    tmdb_api_key: str | None
    max_titles: int
    refresh_hours: int
    request_pause: float
    data_dir: Path
    docs_data_dir: Path
    state_path: Path

    @property
    def tmdb_enabled(self) -> bool:
        return bool(self.tmdb_api_key)


def load_settings(
    max_titles: int | None = None,
    refresh_hours: int | None = None,
    data_dir: Path | None = None,
    docs_data_dir: Path | None = None,
) -> Settings:
    key = (os.environ.get("TMDB_API_KEY") or "").strip() or None
    resolved_data = data_dir or DATA_DIR
    return Settings(
        tmdb_api_key=key,
        max_titles=max_titles or int(os.environ.get("MAX_TITLES", "80")),
        refresh_hours=refresh_hours or int(os.environ.get("REFRESH_HOURS", "72")),
        request_pause=float(os.environ.get("REQUEST_PAUSE", "0.25")),
        data_dir=resolved_data,
        docs_data_dir=docs_data_dir or DOCS_DATA_DIR,
        state_path=resolved_data / "state.json",
    )
