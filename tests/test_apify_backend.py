"""backend="apify" against recorded Apify API answers (real runs of laptime/google-trends-scraper, December 2026).

The same calls as tests/test_google_backend.py; the DataFrames must have the same shape, so switching
backends doesn't break code. (Values can differ by a few points: Google serves slightly different samples
to different networks, and the two fixtures were recorded two weeks apart.)
"""

from __future__ import annotations

import json

import pandas.api.types as ptypes
import pytest
from cassette import FIXTURES, Replayer, mount

from trendsfetch import TrendReq
from trendsfetch._apify import default_level, keyword_input
from trendsfetch._parse import TRENDING_COLUMNS


def test_one_run_serves_time_regions_and_queries(hosted: TrendReq) -> None:
    hosted.build_payload(["coffee"], timeframe="today 12-m", geo="US")
    df = hosted.interest_over_time()
    assert list(df.columns) == ["coffee", "isPartial"]
    assert ptypes.is_integer_dtype(df["coffee"]) and ptypes.is_bool_dtype(df["isPartial"])
    assert 50 <= len(df) <= 54
    states = hosted.interest_by_region()
    assert "California" in states.index and list(states.columns) == ["coffee"]
    rq = hosted.related_queries()
    assert rq["coffee"]["top"] is not None and list(rq["coffee"]["top"].columns) == ["query", "value"]
    assert hosted.apify is not None and hosted.apify.runs == 1


def test_new_region_level_and_topics_cost_one_run_each(hosted: TrendReq) -> None:
    hosted.build_payload(["coffee"], timeframe="today 12-m", geo="US")
    hosted.interest_over_time()
    metros = hosted.interest_by_region(resolution="DMA", inc_geo_code=True)
    assert list(metros.columns) == ["geoCode", "coffee"] and len(metros) > 150
    topics = hosted.related_topics()
    assert set(topics["coffee"]) == {"rising", "top"}
    assert hosted.apify is not None and hosted.apify.runs == 3


def test_comparison(hosted: TrendReq) -> None:
    hosted.build_payload(["coffee", "tea"], timeframe="today 3-m")
    df = hosted.interest_over_time()
    assert list(df.columns) == ["coffee", "tea", "isPartial"]
    countries = hosted.interest_by_region(inc_geo_code=True)
    assert list(countries.columns) == ["geoCode", "coffee", "tea"]
    rq = hosted.related_queries()
    assert list(rq) == ["coffee", "tea"]
    assert rq["coffee"]["top"] is not None and rq["tea"]["top"] is not None
    assert set(rq["coffee"]["top"]["query"]) != set(rq["tea"]["top"]["query"])


def test_trending(hosted: TrendReq) -> None:
    df = hosted.trending_now("US", 4, max_rows=25)
    assert list(df.columns) == TRENDING_COLUMNS and len(df) == 25
    assert ptypes.is_datetime64_any_dtype(df["started"])


def test_same_shapes_as_google(google: TrendReq, hosted: TrendReq) -> None:
    for tr in (google, hosted):
        tr.build_payload(["coffee"], timeframe="today 12-m", geo="US")
    a, b = google.interest_over_time(), hosted.interest_over_time()
    assert list(a.columns) == list(b.columns) and list(a.dtypes) == list(b.dtypes) and a.index.name == b.index.name
    assert len(a) == len(b)
    # Same series where the weeks overlap (the fixtures were recorded two weeks apart, from different networks).
    both = a[["coffee"]].merge(b[["coffee"]], left_index=True, right_index=True, suffixes=("", "_hosted"))
    assert len(both) > 40 and (both["coffee"] - both["coffee_hosted"]).abs().max() <= 15
    ra, rb = google.interest_by_region(), hosted.interest_by_region()
    assert list(ra.columns) == list(rb.columns) and ra.index.name == rb.index.name
    assert set(rb.index) <= set(ra.index)
    qa, qb = google.related_queries()["coffee"]["top"], hosted.related_queries()["coffee"]["top"]
    assert qa is not None and qb is not None and list(qa.columns) == list(qb.columns) and list(qa.dtypes) == list(qb.dtypes)


def test_input_mapping() -> None:
    inp = keyword_input(
        ["coffee", "tea"],
        geo="GB",
        timeframe="2024-01-01 2024-06-30",
        cat=71,
        gprop="froogle",
        hl="de",
        tz=-60,
        data_types=["interestOverTime"],
        region_levels=["subregion"],
        low_volume=True,
    )
    assert inp["searchTerms"] == ["coffee, tea"] and inp["isMultiple"] is True
    assert inp["customTimeRange"] == "2024-01-01 2024-06-30" and "timeRange" not in inp
    assert inp["property"] == "shopping" and inp["category"] == "71" and inp["timezone"] == -60
    assert (
        keyword_input(
            ["x"], geo="", timeframe="today 5-y", cat=0, gprop="", hl="en-US", tz=0, data_types=[], region_levels=[], low_volume=False
        )["timeRange"]
        == "today 5-y"
    )
    assert [default_level(g) for g in ("", "US", "US-CA", "DE-BY")] == ["country", "subregion", "metro", "city"]


def test_error_row_raises(tmp_path) -> None:  # type: ignore[no-untyped-def]
    from trendsfetch import ApifyError

    path = tmp_path / "c.json"
    recorded = json.loads((FIXTURES / "apify.json").read_text())[0]
    recorded["text"] = json.dumps([{"dataType": "error", "error": "Google kept answering 429"}])
    path.write_text(json.dumps([recorded]))
    tr = TrendReq(backend="apify", apify_token="t", tz=0)
    assert tr.apify is not None
    mount(tr.apify.session, Replayer(path))
    tr.build_payload(["coffee"], timeframe="today 12-m", geo="US")
    with pytest.raises(ApifyError, match="429"):
        tr.interest_over_time()
