# Migrating from pytrends


Change one import:

```diff
- from pytrends.request import TrendReq
+ from trendsfetch.request import TrendReq
```

Everything else stays the same:

```python
pytrends = TrendReq(hl="en-US", tz=360, retries=2)
pytrends.build_payload(["python", "javascript"], cat=0, timeframe="today 5-y", geo="", gprop="")

pytrends.interest_over_time()  # DataFrame, same columns and dtypes as pytrends
pytrends.interest_by_region(resolution="COUNTRY", inc_geo_code=True)
pytrends.related_queries()  # {"python": {"top": df, "rising": df}, ...}
pytrends.related_topics()
pytrends.trending_searches(pn="united_states")  # one-column DataFrame, like pytrends
pytrends.suggestions("python")
```

`from pytrends.exceptions import ResponseError` becomes `from trendsfetch.exceptions import ResponseError` (`TooManyRequestsError` exists too).

| pytrends call | trendsfetch |
|---|---|
| `TrendReq(hl, tz, geo, timeout, proxies, retries, backoff_factor, requests_args)` | Same arguments. `proxies` takes one proxy (from a list, the first entry: no rotation). `retries` waits about a minute on HTTP 429. |
| `build_payload(kw_list, cat, timeframe, geo, gprop)` | Same. Up to 5 keywords or topic ids (`/m/02vqfm`). |
| `interest_over_time()` | Same shape: `date` index, one int column per keyword, `isPartial`. |
| `interest_by_region(resolution, inc_low_vol, inc_geo_code)` | Same. `REGION`, `DMA` and `CITY` work for any country, not only the US. |
| `related_queries()`, `related_topics()` | Same dict shapes. Related topics are usually empty: see [Limits](limits.md). |
| `trending_searches(pn)`, `today_searches(pn)`, `realtime_trending_searches(pn)` | Work again, from Google's current Trending Now page (pytrends' endpoints are gone). |
| `suggestions(keyword)`, `categories()` | Same. |
| `top_charts`, `multirange_interest_over_time`, `get_historical_interest` | Not supported (they raise `NotImplementedError` with a pointer). |

New: `trending_now(geo="US", hours=24)`, the full Trending Now list with volumes, growth, start and end times, related searches and categories.

## pytrends vs trendsfetch vs hosted

Checked on 2026-12-02.

| | pytrends 4.9.2 | **trendsfetch** | [Hosted version][hosted] (`backend="apify"`) |
|---|---|---|---|
| Maintained | archived | yes, weekly live canary | yes |
| Interest over time, by region, related queries | yes (worked in our check) | yes | yes |
| Trending searches | HTTP 404 (endpoints retired by Google) | yes (Trending Now page) | yes |
| Type hints, tests on recorded Google answers | no | yes | – |
| Runs on | your IP | your IP | many IPs, on Apify's servers |
| HTTP 429 from Google | raised | paced to avoid it; clear error, optional wait-and-retry | retried on other IPs for you |
| Many keywords, many regions, schedules | your own loop and sleeps | one researcher's pace (see [Limits](limits.md)) | built for it |
| Cost | free | free | $1.50 per 1,000 keyword results |

[hosted]: https://apify.com/laptime/google-trends-scraper?utm_source=github&utm_medium=trendsfetch&fpr=0ojymf
