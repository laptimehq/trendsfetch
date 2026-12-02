from __future__ import annotations

import pandas as pd
import pytest

from trendsfetch._geo import country_code
from trendsfetch._google import strip_xssi
from trendsfetch._parse import interest_by_region_df, interest_over_time_df, related_queries_frames, related_topics_frames, trending_df


def test_strip_xssi() -> None:
    assert strip_xssi(')]}\'\n{"a":1}') == '{"a":1}'
    assert strip_xssi(')]}\',\n{"a":1}') == '{"a":1}'
    assert strip_xssi('{"a":1}') == '{"a":1}'


def test_timeline_partial_and_order() -> None:
    tl = [
        {"time": "1700604800", "value": [10, 3], "hasData": [True, True]},
        {"time": "1700000000", "value": [100, 5], "hasData": [True, True]},
        {"time": "1701209600", "value": [7, 0], "hasData": [True, False], "isPartial": True},
    ]
    df = interest_over_time_df(tl, ["a", "b"])
    assert list(df.columns) == ["a", "b", "isPartial"]
    assert df.index.is_monotonic_increasing
    assert df["a"].tolist() == [100, 10, 7]
    assert df["isPartial"].tolist() == [False, False, True]
    assert str(df.index[0]) == "2023-11-14 22:13:20"


def test_empty_timeline() -> None:
    assert interest_over_time_df([], ["a"]).empty


def test_regions_sorted_with_codes_and_cities() -> None:
    geo = [{"geoCode": "US-WA", "geoName": "Washington", "value": [3]}, {"geoCode": "US-AL", "geoName": "Alabama", "value": [9]}]
    df = interest_by_region_df(geo, ["a"], inc_geo_code=True)
    assert df.index.tolist() == ["Alabama", "Washington"]
    assert list(df.columns) == ["geoCode", "a"]
    cities = interest_by_region_df([{"geoName": "Paris", "coordinates": {"lat": 1, "lng": 2}, "value": [5]}], ["a"], inc_geo_code=True)
    assert list(cities.columns) == ["coordinates", "a"]


def test_related_empty_is_none() -> None:
    out = related_queries_frames([{"rankedKeyword": [{"query": "x", "value": 100}]}, {"rankedKeyword": []}])
    assert out["top"] is not None and out["top"].to_dict("records") == [{"query": "x", "value": 100}]
    assert out["rising"] is None
    assert related_queries_frames([]) == {"top": None, "rising": None}


def test_related_topics_columns() -> None:
    ranked = [
        {
            "rankedKeyword": [
                {
                    "topic": {"mid": "/m/1", "title": "Coffee", "type": "Drink"},
                    "value": 100,
                    "formattedValue": "100",
                    "hasData": True,
                    "link": "/x",
                }
            ]
        },
        {"rankedKeyword": []},
    ]
    out = related_topics_frames(ranked)
    assert out["rising"].empty
    assert {"topic_mid", "topic_title", "topic_type", "value"} <= set(out["top"].columns)


def test_trending_df_from_both_shapes() -> None:
    google_row = {
        "title": "x",
        "geo": "US",
        "startedAt": 1764633600,
        "endedAt": None,
        "searchVolume": 2000,
        "increasePercentage": 1000,
        "trendBreakdown": ["y"],
        "categoryIds": [17],
    }
    actor_row = {
        "title": "x",
        "geo": "US",
        "startedAt": "2025-12-02T00:00:00.000Z",
        "endedAt": None,
        "searchVolume": 2000,
        "increasePercentage": 1000,
        "trendBreakdown": ["y"],
        "categoryIds": [17],
    }
    a, b = trending_df([google_row]), trending_df([actor_row])
    pd.testing.assert_frame_equal(a, b)
    assert a.loc[0, "categories"] == ["Sports"] and bool(a.loc[0, "active"])


@pytest.mark.parametrize(
    "pn,code",
    [
        ("united_states", "US"),
        ("japan", "JP"),
        ("united_kingdom", "GB"),
        ("south_korea", "KR"),
        ("us", "US"),
        ("US-CA", "US-CA"),
        ("Narnia", None),
    ],
)
def test_country_code(pn: str, code: str) -> None:
    assert country_code(pn) == code
