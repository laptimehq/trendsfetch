<div align="center">

<img src="https://raw.githubusercontent.com/laptimehq/trendsfetch/main/docs/media/banner.png" alt="trendsfetch: Google Trends for Python" width="820">

# trendsfetch: Google Trends API for Python

**pytrends is archived. Your Google Trends code doesn't have to be.**

Interest over time, interest by region, related queries and Trending Now, straight into pandas.<br>
Same API as pytrends, fixed for how Google Trends works today, typed, tested,<br>
and checked against Google every week. Free and open source.

[![PyPI](https://img.shields.io/pypi/v/trendsfetch?color=FF5A1F&label=pypi)](https://pypi.org/project/trendsfetch/)
[![Python versions](https://img.shields.io/pypi/pyversions/trendsfetch?color=1D1D1F)](https://pypi.org/project/trendsfetch/)
[![CI](https://github.com/laptimehq/trendsfetch/actions/workflows/ci.yml/badge.svg)](https://github.com/laptimehq/trendsfetch/actions/workflows/ci.yml)
[![MIT](https://img.shields.io/badge/license-MIT-green)](https://github.com/laptimehq/trendsfetch/blob/main/LICENSE)

**[Install](#install)** · **[Moving from pytrends](#moving-from-pytrends)** · [Docs](#docs) · [Hosted version][hosted] · [Report a problem](https://github.com/laptimehq/trendsfetch/issues)

<img src="https://raw.githubusercontent.com/laptimehq/trendsfetch/main/docs/media/chart.png" width="820" alt="A line chart of US Google Trends interest over 5 years for matcha, cold brew and oat milk, fetched with trendsfetch on 2 December 2026: matcha climbs from about 15 to a peak of 100 in 2026">

<sub>Five years of US interest in matcha, cold brew and oat milk: one `build_payload` and one `interest_over_time()` call.</sub>

</div>

## Install

```bash
pip install trendsfetch
```

```python
from trendsfetch import TrendReq

tr = TrendReq(hl="en-US", tz=360)
tr.build_payload(["matcha", "cold brew", "oat milk"], timeframe="today 5-y", geo="US")
df = tr.interest_over_time()  # a pandas DataFrame: date index, one column per keyword
```

Python 3.9 to 3.13. No API key, no Google account.

## Moving from pytrends

[pytrends](https://github.com/GeneralMills/pytrends) stopped at version 4.9.2 in April 2023, and its trending-search endpoints now return HTTP 404. Change one import and the rest of your code keeps working:

```diff
- from pytrends.request import TrendReq
+ from trendsfetch.request import TrendReq
```

Every pytrends method, argument and DataFrame shape, side by side: [docs/migrating-from-pytrends.md](docs/migrating-from-pytrends.md).

## What you get

<table>
<tr>
<td width="50%" valign="top">

**The data**

- `interest_over_time()`: 0-100 interest per keyword, from the past hour to 2004.
- `interest_by_region()`: countries, states, metro areas (DMA) and cities, for any country.
- `related_queries()`: top and rising searches per keyword.
- `trending_now()`: today's Trending Now list with volumes, growth and related searches.
- `suggestions()` and `categories()` for topic ids and category filters.

</td>
<td width="50%" valign="top">

**Built to keep working**

- **Checked every week.** A live canary runs against trends.google.com, so a change on Google's side shows up here first.
- **Paced for you.** Requests are spaced so one script stays under Google's limits; HTTP 429 gives a clear error or waits and retries.
- **Typed and tested.** Type hints throughout and tests that replay recorded Google answers.
- **A command line too:** `trendsfetch "coffee,tea" --geo US --csv > out.csv`

</td>
</tr>
</table>

## Need more than one machine can do?

Google limits how many Trends requests one IP address may send, so trendsfetch is built for one person or one script at a time. For hundreds of keywords, many countries or a schedule, switch one argument and the same code runs on the [hosted version][hosted]:

```python
tr = TrendReq(backend="apify")  # reads APIFY_TOKEN from the environment
```

It spreads requests over many IPs and retries Google's throttling for you: 1,127 of 1,127 keyword results delivered in a load test on 22 November 2026. It costs $1.50 per 1,000 keyword results, and Apify's free plan includes $5 a month, enough for about 3,300.

## FAQ

**Why do I get HTTP 429?** Google throttles busy IP addresses. Pass `retries=2`, slow down with `min_interval=2`, or use `backend="apify"`. Cloud notebooks, CI runners and VPNs share their limit with everyone else on them. More in [docs/limits.md](docs/limits.md).

**Does Google send scrapers fake data?** We compared trendsfetch with trends.google.com in a signed-in browser on the same network: interest over time and by region were identical. The full test: [docs/data-quality.md](docs/data-quality.md).

**Does it give absolute search volumes?** No. Google Trends publishes relative interest (0-100). Trending Now rows carry Google's rounded volume ("200K+").

**Can I compare more than 5 keywords?** Not on one scale in one request. Put one anchor keyword in every batch of 5 and rescale by it.

## Docs

- [Moving from pytrends](docs/migrating-from-pytrends.md): every method and argument, and how trendsfetch compares with pytrends and the hosted version.
- [Limits and rate limits](docs/limits.md): the request budget, sampling, related topics and what to do about HTTP 429.
- [Is the data real?](docs/data-quality.md): the same queries through trendsfetch, the website and the hosted version.
- [Changelog](CHANGELOG.md).

## Contributing

Bug reports with the code that failed help most: [open an issue](https://github.com/laptimehq/trendsfetch/issues). For code:

```bash
uv sync
uv run pytest                     # offline, replays recorded answers from tests/fixtures
uv run ruff check . && uv run mypy
TRENDSFETCH_LIVE=1 uv run pytest tests/test_live.py -v     # live, against trends.google.com
```

A star helps other people find it.

---

<sub>Made by <a href="https://apify.com/laptime?utm_source=github&utm_medium=trendsfetch&fpr=0ojymf">Laptime</a>. Independent open-source library, not affiliated with Google or with the pytrends authors. It reads the same public endpoints trends.google.com uses. MIT licensed.</sub>

[hosted]: https://apify.com/laptime/google-trends-scraper?utm_source=github&utm_medium=trendsfetch&fpr=0ojymf
