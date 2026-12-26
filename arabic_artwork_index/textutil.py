from __future__ import annotations

import re
import unicodedata
from datetime import datetime, timezone

ARABIC_RE = re.compile(r"[\u0600-\u06FF]")
YEAR_RE = re.compile(r"(?:19|20)\d{2}")
NON_ALNUM_RE = re.compile(r"[^a-z0-9\u0600-\u06FF]+")

# Token-aware Arabic artwork markers. Avoid matching ARTWORK, QATAR, STAR, etc.
ARABIC_ART_TOKEN_RE = re.compile(
    r"(?:^|[_\-./\s])(?:AR|ARA|ARABIC|AR-SA|AR_SA|MEA-AR)(?:[_\-./\s]|$)",
    re.IGNORECASE,
)
ENGLISH_ART_TOKEN_RE = re.compile(
    r"(?:^|[_\-./\s])(?:EN|ENG|ENGLISH|EN-US|EN_US)(?:[_\-./\s]|$)",
    re.IGNORECASE,
)
DIMENSION_RE = re.compile(r"(?<!\d)(\d{3,4})x(\d{3,4})(?!\d)", re.IGNORECASE)


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def contains_arabic(value: str | None) -> bool:
    return bool(value and ARABIC_RE.search(value))


def extract_year(value: str | None) -> int | None:
    if not value:
        return None
    match = YEAR_RE.search(value)
    return int(match.group(0)) if match else None


def normalize_title(value: str | None) -> str:
    if not value:
        return ""
    text = unicodedata.normalize("NFKC", value).strip().lower()
    text = YEAR_RE.sub(" ", text)
    text = NON_ALNUM_RE.sub(" ", text)
    return " ".join(text.split())


def titles_match(left: str | None, right: str | None) -> bool:
    a = normalize_title(left)
    b = normalize_title(right)
    if not a or not b:
        return False
    if a == b:
        return True
    return a in b or b in a


def artwork_filename(url: str | None) -> str:
    if not url:
        return ""
    path = url.split("?", 1)[0]
    parts = [p for p in path.split("/") if p]
    if not parts:
        return ""
    last = parts[-1]
    if re.fullmatch(r"\d+x\d+[a-z]*\.(?:jpg|jpeg|png|webp|lsr)", last, re.I) and len(parts) >= 2:
        return parts[-2]
    return last


def looks_like_arabic_artwork(url: str | None, title: str | None = None) -> bool:
    filename = artwork_filename(url)
    if filename and ARABIC_ART_TOKEN_RE.search(filename):
        return True
    if contains_arabic(title) and url:
        # Localized Arabic store listing; treat as official regional artwork unless
        # the filename is explicitly English-only.
        if filename and ENGLISH_ART_TOKEN_RE.search(filename) and not ARABIC_ART_TOKEN_RE.search(filename):
            return False
        return True
    return False


def looks_like_english_artwork(url: str | None) -> bool:
    filename = artwork_filename(url)
    return bool(filename and ENGLISH_ART_TOKEN_RE.search(filename) and not ARABIC_ART_TOKEN_RE.search(filename))


def parse_dimensions(url: str | None, fallback: tuple[int | None, int | None] = (None, None)) -> tuple[int | None, int | None]:
    if url:
        matches = DIMENSION_RE.findall(url)
        if matches:
            width, height = matches[-1]
            return int(width), int(height)
    return fallback


def upgrade_itunes_artwork(url: str | None, size: str = "2000x3000bb.jpg") -> str | None:
    if not url:
        return None
    upgraded = re.sub(r"/\d+x\d+bb\.(?:jpg|png|webp)$", f"/{size}", url, flags=re.I)
    if upgraded == url:
        upgraded = re.sub(r"/\d+x\d+bb\.(?:jpg|png)$", f"/{size}", url, flags=re.I)
    return upgraded


def apple_template_url(template: str | None, width: int = 2000, height: int = 3000, fmt: str = "jpg") -> str | None:
    if not template:
        return None
    return (
        template.replace("{w}", str(width))
        .replace("{h}", str(height))
        .replace("{f}", fmt)
        .replace("{c}", "bb")
    )


def tmdb_image_url(file_path: str | None, size: str = "original") -> str | None:
    if not file_path:
        return None
    return f"https://image.tmdb.org/t/p/{size}{file_path}"
