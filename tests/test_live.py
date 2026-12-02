"""Opt-in live checks against trends.google.com (and the hosted backend). Not run by default.

    TRENDSFETCH_LIVE=1 uv run pytest tests/test_live.py -v
    TRENDSFETCH_LIVE=1 APIFY_TOKEN=... TRENDSFETCH_LIVE_APIFY=1 uv run pytest tests/test_live.py -v   # + hosted (~$0.002)

The weekly GitHub Actions canary runs these, so a Google change shows up as a failing workflow.
"""

from __future__ import annotations

import functools
import os
from typing import Any, Callable

import pytest

from trendsfetch import TrendReq
from trendsfetch.exceptions import TooManyRequestsError

live = pytest.mark.skipif(os.environ.get("TRENDSFETCH_LIVE") != "1", reason="set TRENDSFETCH_LIVE=1 to call trends.google.com")
live_apify = pytest.mark.skipif(
    os.environ.get("TRENDSFETCH_LIVE_APIFY") != "1" or not os.environ.get("APIFY_TOKEN"),
    reason="set TRENDSFETCH_LIVE_APIFY=1 and APIFY_TOKEN for the hosted backend",
)


def skip_on_throttle(fn: Callable[..., None]) -> Callable[..., None]:
    """A 429 means Google throttled this IP (shared CI runners often are), not that an endpoint changed."""

    @functools.wraps(fn)
    def wrapper(*args: Any, **kwargs: Any) -> None:
        try:
            fn(*args, **kwargs)
        except TooManyRequestsError as exc:  # depends on the network
            pytest.skip(f"Google throttled this IP: {exc}")

    return wrapper


@pytest.fixture(scope="module")
def tr() -> TrendReq:
    return TrendReq(tz=0, retries=2)


@live
@pytest.mark.live
@skip_on_throttle
def test_live_keyword(tr: TrendReq) -> None:
    tr.build_payload(["coffee"], timeframe="today 12-m", geo="US")
    df = tr.interest_over_time()
    assert len(df) >= 50 and df["coffee"].max() == 100
    regions = tr.interest_by_region()
    assert len(regions) >= 50
    rq = tr.related_queries()["coffee"]
    assert rq["top"] is not None and len(rq["top"]) >= 10


@live
@pytest.mark.live
@skip_on_throttle
def test_live_comparison(tr: TrendReq) -> None:
    tr.build_payload(["coffee", "tea"], timeframe="today 3-m")
    df = tr.interest_over_time()
    assert list(df.columns) == ["coffee", "tea", "isPartial"] and len(df) >= 80


@live
@pytest.mark.live
@skip_on_throttle
def test_live_trending(tr: TrendReq) -> None:
    assert len(tr.trending_now("US", 24)) >= 50


@live
@pytest.mark.live
@skip_on_throttle
def test_live_suggestions(tr: TrendReq) -> None:
    s = tr.suggestions("coffee")
    if not s:
        # Seen on GitHub's runners (2026-12-02): an empty list there, five topics from a home IP at the same time.
        pytest.skip("Google returned no suggestions to this IP")
    assert all(x.get("mid") and x.get("title") for x in s)


@live_apify
@pytest.mark.live
def test_live_hosted() -> None:
    h = TrendReq(tz=0, backend="apify")
    h.build_payload(["coffee"], timeframe="today 12-m", geo="US")
    assert len(h.interest_over_time()) >= 50
    assert h.related_queries()["coffee"]["top"] is not None
