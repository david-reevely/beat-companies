# beat-companies

One master roster for the four company-driven beat monitors. Add a company
once in `companies.toml`; every tool sees it on its next run.

## What's here
- `companies.toml` — the single source of truth (113 records). Hand-edit this.
- `beat_companies/` — loader that projects the master into each tool's shape.
- `pyproject.toml` — lets you `pip install -e` it into each tool's venv.
- `beat_companies/check.py` — `python -m beat_companies.check` coverage report.

## The model
The master holds **identity + attributes** (id, canonical name, beats,
canada_gate, a default `match` list) plus the **curated per-tool specifics**
that already existed (courts' exact/contains searches, news-release's
url/feed/terms, google-news search phrases). Match *strings* are deliberately
NOT unified — each tool queries a different corpus (vendor legal names, court
party names, news headlines), so each keeps its own match basis. What's shared
is the roster and the per-company attributes.

`for_tool(name)` returns the shape that tool already consumes:
- `for_tool("contracts")`    -> {name, match} (`[company.contracts] match`
  overrides the default, for vendor legal names like MDA Systems Ltd.)
- `for_tool("news_release")` -> {name, sector, color, terms, url?, feed?}
- `for_tool("google_news")`  -> {name, search, canada_gate}
- `for_tool("courts")`       -> {name, searches:[{term, type}]}

Insolvency-monitor and lobbying-digest are intentionally NOT consumers — they
catch everything / use Claude guidance, so they import nothing.

## Coverage rule
Every private company appears in all four tools. Public bodies are scoped:
commercial Crown corps (OPG, Hydro One/Québec, BC Hydro, AECL) go universal;
CSA and the universities are courts-only; the port authorities and Invest
Ottawa keep their current narrower scope. Scope lives in each record's `tools`
list (absent = all four).

## Deploy on the Pi
    # one-time: clone beside the other tools
    cd ~/PythonScripts
    git clone <your-repo-url> beat-companies

    # install into each consuming tool's venv (editable -> reads the one
    # canonical companies.toml at runtime, so an edit is picked up everywhere)
    for tool in contract-monitor news-release-scan google-news-roundup; do
        ~/PythonScripts/$tool/venv/bin/pip install -e ~/PythonScripts/beat-companies
    done
    # courts monitor: same, once you migrate it off GitHub Actions

Optionally point every tool at one shared file regardless of where it's checked
out, via env var in each tool's env.sh:
    export BEAT_COMPANIES_TOML=$HOME/PythonScripts/beat-companies/companies.toml

Keep it fresh by pulling before the daily runs (or right after you push an
edit):
    cd ~/PythonScripts/beat-companies && git pull --quiet

## Adding a company later
Append one block to companies.toml:

    [[company]]
    id    = "acme-robotics"
    name  = "Acme Robotics"
    beats = ["defence"]
    # match defaults to ["Acme Robotics"]; add a [company.courts] block etc.
    # only if you need non-default per-tool behaviour.

Distinctive names need nothing else. Common-word names want a `match` override
(qualified name or legal entities) to avoid false positives.

If the company is in news_release (the default), also record where it
actually publishes releases. Without this, the news-release monitor may never
see it:

    [company.news_release]
    source   = ["cnw"]              # one or more of the values below
    cnw      = "acme-robotics-inc"  # newswire.ca/news/<slug>/, if source has cnw
    verified = 2026-12-06           # date you checked
    note     = "optional free text"

`source` values: `cnw`, `globenewswire`, `businesswire`, `prnewswire`,
`newsfile`, `einpresswire`, `site` (needs `url`, `feed` or `site_search`), and
`none`. Use `url` for a newsroom page that shows dates, `feed` for RSS. Where
neither works (undated or blocked pages), `site_search` is a Google News query
the tool runs instead, e.g. `site_search = "site:aircanada.com"` or
`"site:kyndryl.com Canada"`.
`none` is a deliberate verdict: the company issues no releases, so
google_news mentions are its coverage. A missing `source` means nobody has
checked it.

Check coverage after an edit:

    python -m beat_companies.check

It lists companies with no source, `none` companies that google_news doesn't
watch, `site` without a url, `cnw` without a slug, and checks older than 180
days. `for_tool("news_release")` also prints a one-line summary of the serious
gaps to stderr, so they show up in the tool's cron.log. It never raises.
`for_tool("news_release")` now also returns `source` (a list), plus `cnw` and
`verified` when set. The other three projections are unchanged.

## Notes / things that changed behaviour
- OPG was double-listed in news-release (Nuclear + Energy). It's now one record
  with beats=["nuclear","energy"] and appears once, under its primary beat
  (Nuclear). If you'd rather it show under Energy there, reorder its beats.
- The two TOML syntax errors in the old news-release file (Shearwater, Marshall
  missing a `[`) and the Mondata string-vs-list bug are fixed here by
  construction.
- Aramis is "Aramis Biotechnologies"; Aspartes is a separate record. Both
  health, both universal.
