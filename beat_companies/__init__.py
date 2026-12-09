"""beat_companies — one master roster, projected into each tool's shape.

Usage
-----
    from beat_companies import for_tool, companies, fold

    for c in for_tool("contracts"):      # {"name", "match"}
        ...
    for c in for_tool("google_news"):    # {"name", "search", "canada_gate"}
        ...
    for c in for_tool("news_release"):   # {"name","sector","color","terms","url","feed"}
        ...
    for c in for_tool("courts"):         # {"name","searches":[{"term","type"}]}
        ...

The TOML at COMPANIES_TOML is the single source of truth. Add a company by
appending one [[company]] block there; every tool picks it up on next run.
"""
from __future__ import annotations
import tomllib, unicodedata, re
from pathlib import Path

# Portable path: the master sits next to this package by default, but an env
# override lets the Pi point all tools at one shared checkout.
import os
COMPANIES_TOML = Path(
    os.environ.get("BEAT_COMPANIES_TOML")
    or Path(__file__).resolve().parent.parent / "companies.toml"
)

ALL_TOOLS = ("contracts", "news_release", "google_news", "courts")

_cache: dict | None = None


def fold(s: str) -> str:
    """Accent/punctuation-folding normaliser for substring matching.
    Folds Hydro-Québec -> 'hydro quebec', collapsing the accent/hyphen alias
    burden. Used by the contracts/insolvency-style matchers, NOT by courts
    (which preserves exact/contains semantics verbatim)."""
    s = unicodedata.normalize("NFKD", s)
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    s = re.sub(r"[^a-z0-9]+", " ", s.lower())
    return s.strip()


def _load() -> dict:
    global _cache
    if _cache is None:
        with open(COMPANIES_TOML, "rb") as f:
            _cache = tomllib.load(f)
    return _cache


def _meta() -> dict:
    return _load()["meta"]


def companies() -> list[dict]:
    """All records with defaults applied (private, canada_gate, match, tools)."""
    out = []
    for c in _load()["company"]:
        r = dict(c)
        r.setdefault("private", True)
        r.setdefault("canada_gate", False)
        r.setdefault("match", [r["name"]])
        r.setdefault("tools", list(ALL_TOOLS))
        out.append(r)
    return out


def _in(tool: str, c: dict) -> bool:
    return tool in c.get("tools", ALL_TOOLS)


# ── news_release source channels ─────────────────────────────────────────────
# [company.news_release].source lists where a company actually publishes
# releases. "none" is a deliberate verdict (no release channel; mentions are
# google_news's job). A missing source means nobody has checked.
SOURCES = ("cnw", "globenewswire", "businesswire", "prnewswire", "newsfile",
           "einpresswire", "site", "none")
STALE_DAYS = 180


def _source_list(nr: dict) -> list[str]:
    s = nr.get("source", [])
    return [s] if isinstance(s, str) else list(s)


def _as_date(v):
    """A verified value as a date: TOML date, datetime, or "YYYY-MM-DD" text.
    None when missing or unreadable."""
    import datetime as _dt
    if isinstance(v, _dt.datetime):
        return v.date()
    if isinstance(v, _dt.date):
        return v
    if isinstance(v, str):
        try:
            return _dt.date.fromisoformat(v.strip())
        except ValueError:
            return None
    return None


def check(today=None) -> dict[str, list[str]]:
    """Audit news_release source coverage. Never raises.

    Returns {problem: [company names]} for:
      no_source        - source not set (unchecked; may be unmonitored)
      bad_source       - unknown source value
      site_no_url      - source "site" but no url, feed or site_search
      cnw_no_slug      - source "cnw" but no cnw slug
      none_unwatched   - source "none" and not in google_news: nothing watches it
      stale            - verified more than STALE_DAYS ago
      never_verified   - source set but no verified date (or one that
                         isn't a date: write verified = 2026-12-06, unquoted)
    """
    import datetime as _dt
    today = today or _dt.date.today()
    probs: dict[str, list[str]] = {k: [] for k in (
        "no_source", "bad_source", "site_no_url", "cnw_no_slug",
        "none_unwatched", "stale", "never_verified")}
    for c in companies():
        if not _in("news_release", c):
            continue
        nr = c.get("news_release", {})
        name = nr.get("display", c["name"])
        src = _source_list(nr)
        if not src:
            probs["no_source"].append(name)
            continue
        if any(s not in SOURCES for s in src):
            probs["bad_source"].append(name)
        if "site" in src and not (nr.get("url") or nr.get("feed") or nr.get("site_search")):
            probs["site_no_url"].append(name)
        if "cnw" in src and not nr.get("cnw"):
            probs["cnw_no_slug"].append(name)
        if "none" in src and not _in("google_news", c):
            probs["none_unwatched"].append(name)
        v = _as_date(nr.get("verified"))
        if v is None:
            probs["never_verified"].append(name)
        elif (today - v).days > STALE_DAYS:
            probs["stale"].append(name)
    return probs


_warned = False


def _warn_once() -> None:
    """One stderr line per process when news_release coverage has gaps."""
    global _warned
    if _warned:
        return
    _warned = True
    try:
        p = check()
    except Exception as e:  # a roster typo must never stop a consuming tool
        import sys
        print(f"beat_companies: coverage check failed ({e!r}); "
              "run: python -m beat_companies.check", file=sys.stderr)
        return
    parts = [f"{len(p[k])} {label}" for k, label in (
        ("no_source", "with no source"),
        ("none_unwatched", "with source=none and no google_news"),
        ("bad_source", "with an unknown source")) if p[k]]
    if parts:
        import sys
        print("beat_companies: news_release " + "; ".join(parts)
              + " (run: python -m beat_companies.check)", file=sys.stderr)


def for_tool(tool: str) -> list[dict]:
    if tool == "contracts":
        # [company.contracts] match overrides the default list. Vendor legal
        # names often differ from the brand (MDA Systems Ltd., Kraken Robotic
        # Systems), so contracts can need terms the news tools shouldn't search.
        return [{"name": c["name"],
                 "match": c.get("contracts", {}).get("match", c["match"])}
                for c in companies() if _in(tool, c)]

    if tool == "google_news":
        out = []
        for c in companies():
            if not _in(tool, c):
                continue
            gn = c.get("google_news", {})
            out.append({
                "name": gn.get("display", c["name"]),
                "search": gn.get("search", c["match"]),
                "canada_gate": c["canada_gate"],
            })
        return out

    if tool == "news_release":
        sectors = _meta()["news_release_sectors"]
        colors = _meta()["news_release_colors"]
        out = []
        for c in companies():
            if not _in(tool, c):
                continue
            nr = c.get("news_release", {})
            sector = nr.get("sector") or sectors.get(c["beats"][0], "Other")
            rec = {
                "name": nr.get("display", c["name"]),
                "sector": sector,
                "color": colors.get(sector, colors.get("Other", "#888888")),
                "terms": nr.get("terms", c["match"]),
            }
            if "url" in nr:
                rec["url"] = nr["url"]
            if "feed" in nr:
                rec["feed"] = nr["feed"]
            # Release-channel metadata (additive; older consumers ignore it).
            rec["source"] = _source_list(nr)
            if "cnw" in nr:
                rec["cnw"] = nr["cnw"]
            if "verified" in nr:
                rec["verified"] = str(nr["verified"])  # str() is safe for any type
            if "site_search" in nr:
                rec["site_search"] = nr["site_search"]
            out.append(rec)
        _warn_once()
        return out

    if tool == "courts":
        out = []
        for c in companies():
            if not _in(tool, c):
                continue
            ct = c.get("courts", {})
            searches = ct.get("searches") or [
                {"term": m, "type": "contains"} for m in c["match"]
            ]
            out.append({"name": ct.get("display", c["name"]), "searches": searches})
        return out

    raise ValueError(f"unknown tool {tool!r}; expected one of {ALL_TOOLS}")
