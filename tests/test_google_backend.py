"""The default backend against real trends.google.com answers (captured 2026-11-18; re-record with scripts/record_fixtures.py)."""

from __future__ import annotations

import pandas as pd
import pandas.api.types as ptypes

from trendsfetch import TrendReq
from trendsfetch._parse import TRENDING_COLUMNS


def test_interest_over_time_shape(google: TrendReq) -> None:
    google.build_payload(["coffee"], timeframe="today 12-m", geo="US")
    df = google.interest_over_time()
    assert list(df.columns) == ["coffee", "isPartial"]
    assert df.index.name == "date"
    assert ptypes.is_datetime64_any_dtype(df.index)
    assert ptypes.is_integer_dtype(df["coffee"])
    assert ptypes.is_bool_dtype(df["isPartial"])
    assert 50 <= len(df) <= 54
    assert df["coffee"].max() == 100
    assert df.index.is_monotonic_increasing


def test_interest_by_region_default_and_metro(google: TrendReq) -> None:
    google.build_payload(["coffee"], timeframe="today 12-m", geo="US")
    google.interest_over_time()
    states = google.interest_by_region()
    assert states.index.name == "geoName"
    assert list(states.columns) == ["coffee"]
    assert "California" in states.index
    assert 50 <= len(states) <= 52
    assert states.index.is_monotonic_increasing
    metros = google.interest_by_region(resolution="DMA", inc_geo_code=True)
    assert list(metros.columns) == ["geoCode", "coffee"]
    assert len(metros) > 150


def test_related_queries_and_topics(google: TrendReq) -> None:
    google.build_payload(["coffee"], timeframe="today 12-m", geo="US")
    google.interest_over_time()
    google.interest_by_region()
    google.interest_by_region(resolution="DMA", inc_geo_code=True)
    rq = google.related_queries()
    assert list(rq) == ["coffee"]
    top = rq["coffee"]["top"]
    assert top is not None and list(top.columns) == ["query", "value"]
    assert ptypes.is_integer_dtype(top["value"]) and top["value"].iloc[0] == 100
    assert rq["coffee"]["rising"] is not None
    topics = google.related_topics()
    assert set(topics["coffee"]) == {"rising", "top"}
    assert isinstance(topics["coffee"]["top"], pd.DataFrame)


def test_comparison(google: TrendReq) -> None:
    google.build_payload(["coffee", "tea", "matcha"], timeframe="today 5-y")
    df = google.interest_over_time()
    assert list(df.columns) == ["coffee", "tea", "matcha", "isPartial"]
    assert len(df) > 250 and df[["coffee", "tea", "matcha"]].to_numpy().max() == 100
    countries = google.interest_by_region(inc_geo_code=True)
    assert list(countries.columns) == ["geoCode", "coffee", "tea", "matcha"]
    # Like pytrends: every country Google lists, those without data as 0.
    assert "United Kingdom" in countries.index and len(countries) > 200


def test_suggestions(google: TrendReq) -> None:
    s = google.suggestions("coffee")
    assert s and {"mid", "title", "type"} <= set(s[0])


def test_trending_now(google: TrendReq) -> None:
    df = google.trending_now("US", 24)
    assert list(df.columns) == TRENDING_COLUMNS
    assert len(df) >= 100
    assert df["title"].map(lambda t: isinstance(t, str) and t != "").all()
    assert ptypes.is_datetime64_any_dtype(df["started"])
    top3 = google.trending_now("united_states", 24, max_rows=3)
    assert google.trending_searches(pn="united_states").shape == (len(df), 1)
    assert len(top3) == 3
