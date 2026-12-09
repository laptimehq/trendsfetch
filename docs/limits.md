# Limits and rate limits


trendsfetch is for one person or one script on one machine. It deliberately has no proxy rotation, no bulk mode and no scheduler.

- **Request budget.** From one home IP (2026-12-02), 150 requests at one per second all succeeded. A faster burst right after was throttled, and Google then kept answering 429 on that IP for over an hour (the Trending Now page kept working). Plan for about a hundred keywords per session, spread over time, or use `backend="apify"`.
- **Values are relative and sampled.** Every series is scaled 0-100 within its request. Google computes Trends from a sample, so requests from different networks can differ by a few points (we measured at most 5 points, correlation 0.98-0.997). From one network, repeated requests returned identical values.
- **Related topics are usually empty.** Google labels clients that are not a signed-in browser `USER_TYPE_SCRAPER` and sends them an empty related-topics list. This holds for every Google Trends tool, the hosted version included. Related queries and `suggestions()` still work.
- **Related queries vary.** The top and especially the rising lists change between networks and clients far more than the numbers do (see below).
- **Comparisons:** at most 5 terms on one scale, as on trends.google.com.
- **Classic Explore.** trendsfetch uses the endpoints of Google's classic Explore page, which shows a "Classic Explore is expiring soon" banner (December 2026). If those endpoints change, the weekly canary fails and the fix ships in a new release.

## When Google throttles you (HTTP 429)

Google throttles an IP address that sends many Trends requests in a short time. trendsfetch spaces requests at least one second apart (`min_interval=1.0`). When Google still answers 429, you get a `TooManyRequestsError` that says what happened, or, with `retries=2`, trendsfetch waits about a minute and tries again.

**For many keywords, many regions, schedules, or no 429s, use the [hosted version][hosted].** Change one argument:

```python
import os

os.environ["APIFY_TOKEN"] = "..."  # free Apify account: Settings > API & Integrations

tr = TrendReq(backend="apify")
tr.build_payload(["coffee", "matcha"], timeframe="today 12-m", geo="US")
tr.interest_over_time()  # same DataFrame as above
```

- It runs [laptime/google-trends-scraper][hosted] on Apify, which spreads requests over many IPs and retries Google's 429s. In a load test (2026-11-22) it delivered 1,127 of 1,127 keyword results.
- Price: **$1.50 per 1,000 keyword results** (one keyword or comparison with all its data) and $0.50 per 1,000 Trending Now rows. Terms Google has no data for are free. Apify's free plan includes $5 of usage a month (no card), which covers about 3,300 keyword results.
- One `build_payload` costs one keyword result for interest over time, regions and related queries together. Another region level or related topics adds one more.
- For hundreds of keywords, use the hosted version directly: it takes a list of terms, several countries, a Google Sheet, schedules and only-new Trending Now monitoring.
- From an AI assistant: add `https://mcp.apify.com?tools=laptime/google-trends-scraper` as a remote MCP server.

The hosted version and trendsfetch have the same author ([Laptime](https://apify.com/laptime?utm_source=github&utm_medium=trendsfetch&fpr=0ojymf) on Apify).

[hosted]: https://apify.com/laptime/google-trends-scraper?utm_source=github&utm_medium=trendsfetch&fpr=0ojymf
