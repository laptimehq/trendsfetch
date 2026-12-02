# trendsfetch: Google Trends for Python, a maintained drop-in pytrends replacement

[![CI](https://github.com/jasp-nerd/trendsfetch/actions/workflows/ci.yml/badge.svg)](https://github.com/jasp-nerd/trendsfetch/actions/workflows/ci.yml)
[![Live canary](https://github.com/jasp-nerd/trendsfetch/actions/workflows/canary.yml/badge.svg)](https://github.com/jasp-nerd/trendsfetch/actions/workflows/canary.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

Get Google Trends data into pandas: interest over time, interest by region, related queries, Trending Now and topic suggestions. Same API as **pytrends**, fixed for how trends.google.com works today, typed, tested, with a weekly live check against Google.

[pytrends](https://github.com/GeneralMills/pytrends) is archived: its last release (4.9.2) is from April 2023 and its GitHub repository is read-only with 152 open issues. trendsfetch keeps its interface, so existing code moves with a one-line change.

```bash
pip install trendsfetch
```

```python
from trendsfetch import TrendReq

pytrends = TrendReq(hl="en-US", tz=360)
pytrends.build_payload(["coffee", "matcha"], timeframe="today 12-m", geo="US")
df = pytrends.interest_over_time()          # index: date; columns: coffee, matcha, isPartial
```

**Contents:** [Migrating from pytrends](#migrating-from-pytrends) · [What you get](#what-you-get) · [Command line](#command-line) · [pytrends vs trendsfetch vs hosted](#pytrends-vs-trendsfetch-vs-hosted) · [When Google throttles you](#when-google-throttles-you-http-429) · [Limits](#limits) · [Is the data real?](#is-the-data-real-the-decoy-question) · [FAQ](#faq) · [Development](#development)

## Migrating from pytrends

Change one import:

```diff
- from pytrends.request import TrendReq
+ from trendsfetch.request import TrendReq
```

Everything else stays the same:

```python
pytrends = TrendReq(hl="en-US", tz=360, retries=2)
pytrends.build_payload(["python", "javascript"], cat=0, timeframe="today 5-y", geo="", gprop="")

pytrends.interest_over_time()                       # DataFrame, same columns and dtypes as pytrends
pytrends.interest_by_region(resolution="COUNTRY", inc_geo_code=True)
pytrends.related_queries()                          # {"python": {"top": df, "rising": df}, ...}
pytrends.related_topics()
pytrends.trending_searches(pn="united_states")      # one-column DataFrame, like pytrends
pytrends.suggestions("python")
```

`from pytrends.exceptions import ResponseError` becomes `from trendsfetch.exceptions import ResponseError` (`TooManyRequestsError` exists too).

| pytrends call | trendsfetch |
|---|---|
| `TrendReq(hl, tz, geo, timeout, proxies, retries, backoff_factor, requests_args)` | Same arguments. `proxies` takes one proxy (from a list, the first entry: no rotation). `retries` waits about a minute on HTTP 429. |
| `build_payload(kw_list, cat, timeframe, geo, gprop)` | Same. Up to 5 keywords or topic ids (`/m/02vqfm`). |
| `interest_over_time()` | Same shape: `date` index, one int column per keyword, `isPartial`. |
| `interest_by_region(resolution, inc_low_vol, inc_geo_code)` | Same. `REGION`, `DMA` and `CITY` work for any country, not only the US. |
| `related_queries()`, `related_topics()` | Same dict shapes. Related topics are usually empty: see [Limits](#limits). |
| `trending_searches(pn)`, `today_searches(pn)`, `realtime_trending_searches(pn)` | Work again, from Google's current Trending Now page (pytrends' endpoints are gone). |
| `suggestions(keyword)`, `categories()` | Same. |
| `top_charts`, `multirange_interest_over_time`, `get_historical_interest` | Not supported (they raise `NotImplementedError` with a pointer). |

New: `trending_now(geo="US", hours=24)`, the full Trending Now list with volumes, growth, start and end times, related searches and categories.

## What you get

```python
from trendsfetch import TrendReq

tr = TrendReq(tz=0)
tr.build_payload(["coffee"], timeframe="today 12-m", geo="US")

tr.interest_over_time()                 # 53 weekly rows, 0-100
tr.interest_by_region()                 # US states (Google's default map for a country)
tr.interest_by_region(resolution="DMA") # US metro areas
tr.related_queries()["coffee"]["rising"]

tr.trending_now("US", hours=24)         # title, search_volume, increase_percentage, started, ended,
                                        # active, trend_breakdown, categories, geo
```

Time ranges: `"now 1-H"`, `"now 4-H"`, `"now 1-d"`, `"now 7-d"`, `"today 1-m"`, `"today 3-m"`, `"today 12-m"`, `"today 5-y"`, `"all"`, a date range `"2024-01-01 2024-06-30"` or an hourly range `"2026-11-01T00 2026-11-07T23"` (at most 7 days). `gprop`: `""` (web), `"images"`, `"news"`, `"youtube"`, `"froogle"` (Shopping).

## Command line

```bash
trendsfetch "coffee,tea" --geo US --csv > coffee_tea.csv
trendsfetch "coffee" --geo US --regions REGION
trendsfetch "coffee" --related --json
trendsfetch --trending GB --hours 4
```

## pytrends vs trendsfetch vs hosted

Checked on 2026-12-02.

| | pytrends 4.9.2 | **trendsfetch** | [Hosted version][hosted] (`backend="apify"`) |
|---|---|---|---|
| Maintained | archived | yes, weekly live canary | yes |
| Interest over time, by region, related queries | yes, when Google lets it through | yes | yes |
| Trending searches | endpoints retired by Google | yes (Trending Now page) | yes |
| Type hints, tests on recorded Google answers | no | yes | – |
| Runs on | your IP | your IP | many IPs, on Apify's servers |
| HTTP 429 from Google | raised | paced to avoid it; clear error, optional wait-and-retry | retried on other IPs for you |
| Many keywords, many regions, schedules | your own loop and sleeps | one researcher's pace (see [Limits](#limits)) | built for it |
| Cost | free | free | $1.50 per 1,000 keyword results |

## When Google throttles you (HTTP 429)

Google throttles an IP address that sends many Trends requests in a short time. trendsfetch spaces requests at least one second apart (`min_interval=1.0`). When Google still answers 429, you get a `TooManyRequestsError` that says what happened, or, with `retries=2`, trendsfetch waits about a minute and tries again.

**For many keywords, many regions, schedules, or no 429s, use the [hosted version][hosted].** Change one argument:

```python
import os
os.environ["APIFY_TOKEN"] = "..."            # free Apify account: Settings > API & Integrations

tr = TrendReq(backend="apify")
tr.build_payload(["coffee", "matcha"], timeframe="today 12-m", geo="US")
tr.interest_over_time()                       # same DataFrame as above
```

- It runs [laptime/google-trends-scraper][hosted] on Apify, which spreads requests over many IPs and retries Google's 429s. In a load test (2026-11-22) it delivered 1,127 of 1,127 keyword results.
- Price: **$1.50 per 1,000 keyword results** (one keyword or comparison with all its data) and $0.50 per 1,000 Trending Now rows. Terms Google has no data for are free. Apify's free plan includes $5 of usage a month (no card), which covers about 3,300 keyword results.
- One `build_payload` costs one keyword result for interest over time, regions and related queries together. Another region level or related topics adds one more.
- For hundreds of keywords, use the hosted version directly: it takes a list of terms, several countries, a Google Sheet, schedules and only-new Trending Now monitoring.
- From an AI assistant: add `https://mcp.apify.com?tools=laptime/google-trends-scraper` as a remote MCP server.

The hosted version and trendsfetch have the same author. Links to it are referral links: if you sign up through one, the author gets a commission from Apify, at no cost to you.

## Limits

trendsfetch is for one person or one script on one machine. It deliberately has no proxy rotation, no bulk mode and no scheduler.

- **Request budget.** From one home IP (2026-12-02), 150 requests at one per second all succeeded. A faster burst right after was throttled, and the IP then stayed throttled for more than 10 minutes. Plan for about a hundred keywords per session, or use `backend="apify"`.
- **Values are relative and sampled.** Every series is scaled 0-100 within its request. Google computes Trends from a sample, so requests from different networks can differ by a few points (we measured at most 5 points, correlation 0.98-0.997). From one network, repeated requests returned identical values.
- **Related topics are usually empty.** Google labels clients that are not a signed-in browser `USER_TYPE_SCRAPER` and sends them an empty related-topics list. This holds for every Google Trends tool, the hosted version included. Related queries and `suggestions()` still work.
- **Related queries vary.** The top and especially the rising lists change between networks and clients far more than the numbers do (see below).
- **Comparisons:** at most 5 terms on one scale, as on trends.google.com.
- **Classic Explore.** trendsfetch uses the endpoints of Google's classic Explore page, which shows a "Classic Explore is expiring soon" banner (December 2026). If those endpoints change, the weekly canary fails and the fix ships in a new release.

## Is the data real? (the decoy question)

Some posts and scraper listings say Google serves fake "decoy" data to scrapers. We checked on 2026-12-02 by loading the same queries three ways: trendsfetch from a home IP in the Netherlands (Google labelled it `USER_TYPE_SCRAPER`), trends.google.com in a signed-in Chrome on the same network (labelled `USER_TYPE_LEGIT_USER`), and the hosted version on Apify's US IPs. Queries: python, air fryer and coffee (US, past 12 months) and matcha vs tea (GB, past 5 years).

| Data | trendsfetch vs the website (same network) | hosted vs trendsfetch (different networks) |
|---|---|---|
| Interest over time | **identical** (all 53-262 points; only the still-incomplete last period moved between page loads) | 1-2 points apart on average, at most 5 |
| Interest by region | **identical** | at most 4 points apart |
| Related queries, top 25 | 12-19 shared | 16-23 shared |
| Related queries, rising 25 | 4-15 shared | 1-23 shared |

- The odd entries that get called decoys (for example "walmart near me" under python, "hotel booking" and "laptop stand" under air fryer, "sports scores today" under coffee) also appear **on trends.google.com in the signed-in browser**, so they are not something only scrapers get. For air fryer, the signed-in page listed six of them as "Breakout"; trendsfetch's list had none.
- Conclusion: the numbers match the website. Related-query lists, rising ones most of all, are noisy for every viewer and differ between requests. Treat them as hints.

## FAQ

**Why do I get HTTP 429?** Google throttles busy IPs. Wait a few minutes, pass `retries=2`, slow down with `min_interval=2`, or use `backend="apify"`. Shared IPs (cloud notebooks, CI runners, VPNs) share Google's limit with everyone else on them.

**Does it give absolute search volumes?** No. Google Trends publishes relative interest (0-100). Trending Now rows carry Google's rounded volume ("200K+").

**Why are related topics empty?** Google withholds them from clients that are not a signed-in browser, and trendsfetch doesn't sign in to Google accounts.

**Can I compare more than 5 keywords?** Not on one scale in one request. A common approach: put one anchor keyword in every batch of 5 and rescale by it.

**Do I need the hosted backend?** No. trendsfetch works fully on its own; the hosted backend is optional, for volume.

**Is this affiliated with Google?** No. It reads the same public endpoints the trends.google.com website uses. Check Google's terms for your use case.

## Development

```bash
uv sync
uv run pytest                     # offline: replays recorded answers from tests/fixtures
uv run ruff check . && uv run mypy
TRENDSFETCH_LIVE=1 uv run pytest tests/test_live.py -v     # live, against trends.google.com
uv run python scripts/record_fixtures.py                   # re-record after Google changes a payload
```

## License

MIT. Not affiliated with Google or with the pytrends authors.

[hosted]: https://apify.com/laptime/google-trends-scraper?utm_source=github&utm_medium=trendsfetch{{AFFILIATE}}
