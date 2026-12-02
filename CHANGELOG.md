# Changelog

## 0.1.1 (2026-12-02)

- Package metadata lists Python 3.9 to 3.13 (all tested in CI), so PyPI and the README badge show the supported versions.

## 0.1.0 (2026-12-02)

- First release: pytrends-compatible `TrendReq` (`build_payload`, `interest_over_time`, `interest_by_region`, `related_queries`, `related_topics`, `trending_searches`, `today_searches`, `realtime_trending_searches`, `suggestions`, `categories`) returning pandas DataFrames shaped like pytrends'.
- Current trends.google.com flow: the NID cookie handshake on the first explore call, the Trending Now page (`trending_now`).
- Polite by default: at least 1 s between requests, a plain `TooManyRequestsError` on HTTP 429, optional wait-and-retry (`retries`).
- `backend="apify"`: the same calls on the hosted Google Trends Actor (`APIFY_TOKEN`), same DataFrames.
- `trendsfetch` command line; typed (`py.typed`); tests on recorded answers; weekly live canary workflow.
