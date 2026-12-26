from __future__ import annotations

from typing import Any

from arabic_artwork_index.textutil import extract_year, normalize_title, titles_match


def year_close(left: int | None, right: int | None, tolerance: int = 1) -> bool:
    if left is None or right is None:
        return True
    return abs(int(left) - int(right)) <= tolerance


def score_candidate(query: dict[str, Any], candidate: dict[str, Any]) -> float:
    score = 0.0
    q_titles = [query.get("title_en"), query.get("title_ar"), query.get("title")]
    c_titles = [
        candidate.get("title"),
        candidate.get("name"),
        candidate.get("original_title"),
        candidate.get("original_name"),
        candidate.get("title_en"),
        candidate.get("title_ar"),
    ]
    matched = False
    for qt in q_titles:
        for ct in c_titles:
            if titles_match(qt, ct):
                matched = True
                if normalize_title(qt) == normalize_title(ct):
                    score += 6
                else:
                    score += 3
    if not matched:
        return 0.0
    q_year = query.get("year") or extract_year(query.get("title") or query.get("title_en"))
    c_year = candidate.get("year") or extract_year(
        candidate.get("release_date") or candidate.get("first_air_date") or ""
    )
    if q_year and c_year:
        if int(q_year) == int(c_year):
            score += 3
        elif year_close(q_year, c_year):
            score += 1
        else:
            score -= 4
    q_type = query.get("media_type")
    c_type = candidate.get("media_type")
    if q_type and c_type and q_type == c_type:
        score += 1
    return score


def best_match(query: dict[str, Any], candidates: list[dict[str, Any]], minimum: float = 4.0) -> dict[str, Any] | None:
    ranked = []
    for candidate in candidates:
        value = score_candidate(query, candidate)
        if value >= minimum:
            ranked.append((value, candidate))
    if not ranked:
        return None
    ranked.sort(key=lambda item: item[0], reverse=True)
    return ranked[0][1]
