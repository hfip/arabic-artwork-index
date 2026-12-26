from __future__ import annotations

import argparse
import json
import sys

from arabic_artwork_index.config import load_settings
from arabic_artwork_index.scanner import Scanner


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Scan Arabic posters and logos for movies and TV shows.")
    parser.add_argument("--max-titles", type=int, default=None, help="Maximum titles to scan this run")
    parser.add_argument("--refresh-hours", type=int, default=None, help="Reuse cached title scans newer than this")
    parser.add_argument("--json", action="store_true", help="Print machine-readable summary")
    args = parser.parse_args(argv)

    settings = load_settings(max_titles=args.max_titles, refresh_hours=args.refresh_hours)
    scanner = Scanner(settings)
    result = scanner.run()
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        mode = "TMDB + Apple" if settings.tmdb_enabled else "Apple/iTunes SA العام (بدون مفتاح TMDB)"
        print(f"الوضع: {mode}")
        print(f"العناوين: {result['titles']}")
        print(f"الفجوات: {result['gaps']}")
        print(f"تحديثات جديدة: {result['events']}")
        print(f"تغيّر الفهرس: {'نعم' if result['changed'] else 'لا'}")
        if not settings.tmdb_enabled:
            print("ملاحظة: أضف TMDB_API_KEY لتفعيل فحص TMDB وكشف الفجوات الكامل.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
