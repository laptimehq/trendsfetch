"""Google Trends payloads -> pandas DataFrames, shaped exactly like pytrends' results.

Both backends feed these functions Google's own field names (the hosted Actor keeps
them), so a DataFrame looks the same whichever backend produced it.
"""

from __future__ import annotations

import json
import re
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence

import pandas as pd

# ---------------------------------------------------------------- interest over time


def interest_over_time_df(timeline: Sequence[Mapping[str, Any]], kw_list: Sequence[str]) -> pd.DataFrame:
    """One row per period, one int column per keyword, plus ``isPartial`` (bool).

    The index is ``date`` (naive UTC timestamps), like pytrends.
    """
    if not timeline:
        return pd.DataFrame()
    dates = pd.to_datetime([float(p["time"]) for p in timeline], unit="s")
    data: Dict[str, Any] = {}
    for i, kw in enumerate(kw_list):
        data[kw] = [int(_at(p.get("value"), i)) for p in timeline]
    data["isPartial"] = [bool(p.get("isPartial", False)) for p in timeline]
    df = pd.DataFrame(data, index=pd.Index(dates, name="date"))
    return df.sort_index()


def _at(values: Any, i: int) -> Any:
    try:
        return values[i]
    except (IndexError, TypeError, KeyError):
        return 0


# ---------------------------------------------------------------- interest by region


def interest_by_region_df(geo_map: Sequence[Mapping[str, Any]], kw_list: Sequence[str], inc_geo_code: bool = False) -> pd.DataFrame:
    """One row per region (index ``geoName``, sorted), one int column per keyword.

    With ``inc_geo_code`` a ``geoCode`` column comes first (``coordinates`` for cities,
    which have no code), like pytrends.
    """
    if not geo_map:
        return pd.DataFrame()
    has_code = any(g.get("geoCode") for g in geo_map)
    geo_column = "geoCode" if has_code else "coordinates"
    data: Dict[str, Any] = {}
    if inc_geo_code:
        data[geo_column] = [g.get(geo_column) for g in geo_map]
    for i, kw in enumerate(kw_list):
        data[kw] = [int(_at(g.get("value"), i)) for g in geo_map]
    df = pd.DataFrame(data, index=pd.Index([g.get("geoName", "") for g in geo_map], name="geoName"))
    return df.sort_index(kind="mergesort")


# ---------------------------------------------------------------- related queries / topics


def related_queries_frames(ranked_list: Sequence[Mapping[str, Any]]) -> Dict[str, Optional[pd.DataFrame]]:
    """``{"top": DataFrame[query, value], "rising": DataFrame[query, value]}``; None for an empty list."""

    def frame(i: int) -> Optional[pd.DataFrame]:
        rows = _ranked(ranked_list, i)
        if not rows:
            return None
        return pd.DataFrame({"query": [str(r.get("query", "")) for r in rows], "value": [int(r.get("value", 0)) for r in rows]})

    return {"top": frame(0), "rising": frame(1)}


def related_topics_frames(ranked_list: Sequence[Mapping[str, Any]]) -> Dict[str, pd.DataFrame]:
    """``{"rising": DataFrame, "top": DataFrame}`` flattened with ``pd.json_normalize`` (topic_mid, topic_title, ...)."""
    out: Dict[str, pd.DataFrame] = {}
    for name, i in (("rising", 1), ("top", 0)):
        rows = _ranked(ranked_list, i)
        out[name] = pd.json_normalize([dict(r) for r in rows], sep="_") if rows else pd.DataFrame()
    return out


def _ranked(ranked_list: Sequence[Mapping[str, Any]], i: int) -> List[Mapping[str, Any]]:
    try:
        return list(ranked_list[i].get("rankedKeyword") or [])
    except (IndexError, AttributeError):
        return []


# ---------------------------------------------------------------- suggestions, categories


def suggestions_list(payload: Mapping[str, Any]) -> List[Dict[str, Any]]:
    return [dict(t) for t in (payload.get("default") or {}).get("topics") or []]


# ---------------------------------------------------------------- Trending Now

TRENDING_CATEGORIES: Dict[int, str] = {
    1: "Autos and Vehicles",
    2: "Beauty and Fashion",
    3: "Business and Finance",
    4: "Entertainment",
    5: "Food and Drink",
    6: "Games",
    7: "Health",
    8: "Hobbies and Leisure",
    9: "Jobs and Education",
    10: "Law and Government",
    11: "Other",
    13: "Pets and Animals",
    14: "Politics",
    15: "Science",
    16: "Shopping",
    17: "Sports",
    18: "Technology",
    19: "Travel and Transportation",
    20: "Climate",
}

TRENDING_COLUMNS = [
    "title",
    "search_volume",
    "increase_percentage",
    "started",
    "ended",
    "active",
    "trend_breakdown",
    "categories",
    "geo",
]

_INIT_DATA = re.compile(r"AF_initDataCallback\(\{key:\s*'([^']+)'[\s\S]*?data:")


def _init_data(html: str) -> Iterable[Any]:
    for m in _INIT_DATA.finditer(html):
        start = m.end()
        end = html.find(", sideChannel:", start)
        if end < 0:
            continue
        try:
            yield json.loads(html[start:end])
        except ValueError:
            continue


def _is_trend_row(r: Any) -> bool:
    return isinstance(r, list) and len(r) > 3 and isinstance(r[0], str) and isinstance(r[2], str) and isinstance(r[3], list)


def _ts(v: Any) -> Optional[float]:
    return v[0] if isinstance(v, list) and v and isinstance(v[0], (int, float)) else None


def parse_trending_page(html: str) -> Optional[List[Dict[str, Any]]]:
    """The trends embedded in a Trending Now page (``/trending?geo=..&hours=..``), in page order.

    Returns None when the page holds no trend list (unknown country or a changed page).
    """
    for data in _init_data(html):
        rows = data[1] if isinstance(data, list) and len(data) > 1 else None
        if not isinstance(rows, list):
            continue
        if rows and not all(_is_trend_row(r) for r in rows):
            continue
        if not rows and data[0] is not None:
            continue
        out = []
        for x in rows:
            out.append(
                {
                    "title": str(x[0]),
                    "geo": str(x[2]),
                    "startedAt": _ts(x[3]),
                    "endedAt": _ts(x[4]) if len(x) > 4 else None,
                    "searchVolume": x[6] if len(x) > 6 and isinstance(x[6], (int, float)) else None,
                    "increasePercentage": x[8] if len(x) > 8 and isinstance(x[8], (int, float)) else None,
                    "trendBreakdown": [str(t) for t in x[9]] if len(x) > 9 and isinstance(x[9], list) else [],
                    "categoryIds": [c for c in x[10] if isinstance(c, int)] if len(x) > 10 and isinstance(x[10], list) else [],
                }
            )
        return out
    return None


def trending_df(rows: Sequence[Mapping[str, Any]]) -> pd.DataFrame:
    """Trending Now rows (Google's page or the hosted Actor's items) as one DataFrame."""

    def when(v: Any) -> Any:
        if v is None or v == "":
            return pd.NaT
        if isinstance(v, (int, float)):
            return pd.Timestamp(int(v), unit="s")
        return pd.Timestamp(v).tz_convert(None) if pd.Timestamp(v).tzinfo else pd.Timestamp(v)

    records = []
    for r in rows:
        ids = list(r.get("categoryIds") or [])
        records.append(
            {
                "title": r.get("title"),
                "search_volume": r.get("searchVolume"),
                "increase_percentage": r.get("increasePercentage"),
                "started": when(r.get("startedAt")),
                "ended": when(r.get("endedAt")),
                "active": r.get("endedAt") in (None, ""),
                "trend_breakdown": list(r.get("trendBreakdown") or []),
                "categories": [TRENDING_CATEGORIES.get(int(c), f"Category {c}") for c in ids],
                "geo": r.get("geo"),
            }
        )
    df = pd.DataFrame.from_records(records, columns=TRENDING_COLUMNS)
    if not df.empty:
        df["search_volume"] = df["search_volume"].astype("Int64")
        df["increase_percentage"] = df["increase_percentage"].astype("Int64")
        df["started"] = pd.to_datetime(df["started"])
        df["ended"] = pd.to_datetime(df["ended"])
    return df
