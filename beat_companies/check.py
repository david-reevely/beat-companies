"""Report news_release source coverage gaps.

    python -m beat_companies.check
"""
from . import check, STALE_DAYS

LABELS = {
    "no_source": "No source set (unchecked, may be unmonitored)",
    "none_unwatched": "source = none but not in google_news (nothing watches these)",
    "bad_source": "Unknown source value",
    "site_no_url": "source includes site but no url, feed or site_search",
    "cnw_no_slug": "source includes cnw but no cnw slug",
    "stale": f"Verified more than {STALE_DAYS} days ago",
    "never_verified": "Source set but never verified",
}


def main() -> int:
    probs = check()
    total = 0
    for key, label in LABELS.items():
        names = probs[key]
        if not names:
            continue
        total += len(names)
        print(f"{label} ({len(names)}):")
        for n in sorted(names):
            print(f"  - {n}")
        print()
    if not total:
        print("news_release sources: no problems.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
