"""``TrendReq``: the pytrends API, maintained.

Replace ``from pytrends.request import TrendReq`` with
``from trendsfetch.request import TrendReq`` and the common calls work as before.
"""

from __future__ import annotations

import json
import logging
import warnings
from typing import Any, Dict, FrozenSet, List, Mapping, Optional, Sequence, Tuple, Union

import pandas as pd

from . import _apify, _parse
from ._geo import country_code
from ._google import ORIGIN, GoogleSession, Timeout
from .exceptions import ResponseError

log = logging.getLogger("trendsfetch")

Backend = str  # "google" | "apify"

RESOLUTIONS = ("COUNTRY", "REGION", "DMA", "CITY")
TRENDING_HOURS = (4, 24, 48, 168)


class TrendReq:
    """Google Trends client with pytrends' interface.

    Args (pytrends-compatible):
        hl: language of Google's labels, e.g. ``"en-US"``.
        tz: minutes WEST of UTC (pytrends' default 360 = UTC-6). Affects labels and hourly buckets.
        geo: kept for compatibility (pytrends used it for the cookie request).
        timeout: ``requests`` timeout, seconds or ``(connect, read)``.
        proxies: one proxy URL (or a list; only the first is used, trendsfetch doesn't rotate).
        retries: on HTTP 429 wait about a minute and retry this many times (0 = raise at once).
        backoff_factor: base of the wait between retries for other errors.
        requests_args: extra ``requests`` keyword arguments (``headers``, ``verify``, ...).

    trendsfetch additions (keyword-only):
        backend: ``"google"`` (default; your own IP) or ``"apify"`` (the hosted Actor; needs ``APIFY_TOKEN``).
        apify_token: token for ``backend="apify"`` if not in the environment.
        min_interval: minimum seconds between two requests to Google (default 1.0).
    """

    GET_METHOD = "get"
    POST_METHOD = "post"
    GENERAL_URL = f"{ORIGIN}/trends/api/explore"
    INTEREST_OVER_TIME_URL = f"{ORIGIN}/trends/api/widgetdata/multiline"
    INTEREST_BY_REGION_URL = f"{ORIGIN}/trends/api/widgetdata/comparedgeo"
    RELATED_QUERIES_URL = f"{ORIGIN}/trends/api/widgetdata/relatedsearches"
    SUGGESTIONS_URL = f"{ORIGIN}/trends/api/autocomplete/"
    CATEGORIES_URL = f"{ORIGIN}/trends/api/explore/pickers/category"
    TRENDING_URL = f"{ORIGIN}/trending"

    def __init__(
        self,
        hl: str = "en-US",
        tz: int = 360,
        geo: str = "",
        timeout: Timeout = (2, 5),
        proxies: Union[str, List[str], Dict[str, str]] = "",
        retries: int = 0,
        backoff_factor: float = 0,
        requests_args: Optional[Mapping[str, Any]] = None,
        *,
        backend: Backend = "google",
        apify_token: Optional[str] = None,
        min_interval: float = 1.0,
    ) -> None:
        if backend not in ("google", "apify"):
            raise ValueError("backend must be 'google' or 'apify'")
        self.hl = hl
        self.tz = tz
        self.geo = geo
        self.backend = backend
        self.google = GoogleSession(
            timeout=timeout,
            proxies=proxies,
            retries=retries,
            backoff_factor=backoff_factor,
            requests_args=requests_args,
            min_interval=min_interval,
        )
        self.apify: Optional[_apify.ApifyBackend] = _apify.ApifyBackend(apify_token) if backend == "apify" else None
        # The current payload (build_payload), named like pytrends' attributes.
        self.kw_list: List[str] = []
        self.cat = 0
        self.timeframe = "today 5-y"
        self.gprop = ""
        self.token_payload: Dict[str, Any] = {}
        self.interest_over_time_widget: Dict[str, Any] = {}
        self.interest_by_region_widget: Dict[str, Any] = {}
        self.related_topics_widget_list: List[Dict[str, Any]] = []
        self.related_queries_widget_list: List[Dict[str, Any]] = []
        self._apify_runs: List[Tuple[FrozenSet[str], FrozenSet[str], bool, Dict[str, Any]]] = []

    # ------------------------------------------------------------------ payload

    def build_payload(self, kw_list: Sequence[str], cat: int = 0, timeframe: str = "today 5-y", geo: str = "", gprop: str = "") -> None:
        """Sets the query: up to 5 keywords (or topic ids like ``/m/02vqfm``) compared on one scale.

        ``timeframe``: ``"today 5-y"``, ``"today 12-m"``, ``"today 3-m"``, ``"today 1-m"``, ``"now 7-d"``,
        ``"now 1-d"``, ``"now 4-H"``, ``"now 1-H"``, ``"all"``, ``"2024-01-01 2024-06-30"`` or
        ``"2026-11-01T00 2026-11-07T23"``. ``gprop``: ``""`` (web), ``"images"``, ``"news"``, ``"youtube"``, ``"froogle"``.
        """
        kws = [str(k) for k in kw_list]
        if not kws:
            raise ValueError("kw_list needs at least one keyword")
        if len(kws) > 5:
            raise ValueError("Keywords must be at most 5 (Google compares up to 5 terms on one scale)")
        if gprop not in ("", "images", "news", "youtube", "froogle"):
            raise ValueError("gprop must be empty (web), images, news, youtube or froogle")
        self.kw_list = kws
        self.cat = int(cat or 0)
        self.timeframe = timeframe
        self.geo = geo or ""
        self.gprop = gprop
        self.token_payload = {
            "hl": self.hl,
            "tz": self.tz,
            "req": {
                "comparisonItem": [{"keyword": k, "time": timeframe, "geo": self.geo} for k in kws],
                "category": self.cat,
                "property": gprop,
            },
        }
        self._apify_runs = []
        if self.backend == "google":
            self._tokens()

    def _tokens(self) -> None:
        params = {**self.token_payload, "req": json.dumps(self.token_payload["req"])}
        widgets = self.google.get_json(self.GENERAL_URL, params, kind="explore").get("widgets", [])
        self.related_queries_widget_list = []
        self.related_topics_widget_list = []
        self.interest_over_time_widget = {}
        self.interest_by_region_widget = {}
        for w in widgets:
            wid = w.get("id", "")
            if wid == "TIMESERIES":
                self.interest_over_time_widget = w
            elif wid == "GEO_MAP" and not self.interest_by_region_widget:
                self.interest_by_region_widget = w
            elif wid.startswith("RELATED_TOPICS"):
                self.related_topics_widget_list.append(w)
            elif wid.startswith("RELATED_QUERIES"):
                self.related_queries_widget_list.append(w)

    def _require_payload(self) -> None:
        if not self.kw_list:
            raise ValueError("Call build_payload(kw_list, ...) first")

    def _widget_get(self, url: str, widget: Mapping[str, Any], req: Optional[Mapping[str, Any]] = None) -> Any:
        params = {"req": json.dumps(req if req is not None else widget["request"]), "token": widget["token"], "tz": self.tz, "hl": self.hl}
        return self.google.get_json(url, params)

    # ------------------------------------------------------------------ hosted runs

    def _hosted_keyword(self, data_type: str, level: Optional[str] = None, low_volume: bool = False) -> Dict[str, Any]:
        """The Actor's keyword row covering ``data_type`` (and region level); one paid run per new need."""
        assert self.apify is not None
        need_types = {data_type}
        need_levels = {level} if level else set()
        for types, levels, low, item in self._apify_runs:
            if need_types <= types and need_levels <= levels and (not need_levels or low == low_volume):
                return item
        # One keyword result costs the same for every data type, so fetch the usual set at once.
        types = frozenset({"interestOverTime", "interestByRegion", "relatedQueries"} | need_types)
        levels = frozenset({_apify.default_level(self.geo)} | need_levels)
        actor_input = _apify.keyword_input(
            self.kw_list,
            geo=self.geo,
            timeframe=self.timeframe,
            cat=self.cat,
            gprop=self.gprop,
            hl=self.hl,
            tz=self.tz,
            data_types=sorted(types),
            region_levels=sorted(levels),
            low_volume=low_volume,
        )
        item = _apify.keyword_item(self.apify.run(actor_input))
        self._apify_runs.append((types, levels, low_volume, item))
        return item

    # ------------------------------------------------------------------ data

    def interest_over_time(self) -> pd.DataFrame:
        """Interest over time: index ``date``, one int column (0-100) per keyword, plus ``isPartial``."""
        self._require_payload()
        if self.backend == "apify":
            timeline = self._hosted_keyword("interestOverTime").get("interestOverTime_timelineData") or []
        else:
            if not self.interest_over_time_widget:
                return pd.DataFrame()
            timeline = (self._widget_get(self.INTEREST_OVER_TIME_URL, self.interest_over_time_widget).get("default") or {}).get(
                "timelineData"
            ) or []
        return _parse.interest_over_time_df(timeline, self.kw_list)

    def interest_by_region(self, resolution: str = "COUNTRY", inc_low_vol: bool = False, inc_geo_code: bool = False) -> pd.DataFrame:
        """Interest by region: index ``geoName``, one int column (0-100) per keyword.

        ``resolution``: ``"COUNTRY"`` (worldwide queries), ``"REGION"`` (states, provinces), ``"DMA"`` (US metros)
        or ``"CITY"``. For a query inside a country, ``"COUNTRY"`` means that country's default map (its regions),
        as in pytrends.
        """
        self._require_payload()
        resolution = resolution.upper()
        if resolution not in RESOLUTIONS:
            raise ValueError(f"resolution must be one of {', '.join(RESOLUTIONS)}")
        explicit = not (self.geo and resolution == "COUNTRY")
        if self.backend == "apify":
            level = _apify.LEVEL_BY_RESOLUTION[resolution] if explicit else _apify.default_level(self.geo)
            item = self._hosted_keyword("interestByRegion", level, inc_low_vol)
            geo_map = _apify.geo_map(item, level)
        else:
            if not self.interest_by_region_widget:
                return pd.DataFrame()
            req = dict(self.interest_by_region_widget["request"])
            if explicit:
                req["resolution"] = resolution
            req["includeLowSearchVolumeGeos"] = inc_low_vol
            geo_map = (self._widget_get(self.INTEREST_BY_REGION_URL, self.interest_by_region_widget, req).get("default") or {}).get(
                "geoMapData"
            ) or []
        return _parse.interest_by_region_df(geo_map, self.kw_list, inc_geo_code)

    def related_queries(self) -> Dict[str, Dict[str, Optional[pd.DataFrame]]]:
        """``{keyword: {"top": DataFrame[query, value], "rising": DataFrame[query, value]}}`` (None when Google has none)."""
        self._require_payload()
        out: Dict[str, Dict[str, Optional[pd.DataFrame]]] = {}
        if self.backend == "apify":
            item = self._hosted_keyword("relatedQueries")
            for kw in self.kw_list:
                out[kw] = _parse.related_queries_frames(_apify.ranked_list(item, "relatedQueries", kw, len(self.kw_list)))
            return out
        for kw, widget in self._per_keyword(self.related_queries_widget_list):
            ranked = (self._widget_get(self.RELATED_QUERIES_URL, widget).get("default") or {}).get("rankedList") or []
            out[kw] = _parse.related_queries_frames(ranked)
        return out

    def related_topics(self) -> Dict[str, Dict[str, pd.DataFrame]]:
        """``{keyword: {"rising": DataFrame, "top": DataFrame}}``.

        Google withholds related topics from signed-out clients (it labels them ``USER_TYPE_SCRAPER``), so these
        are usually empty DataFrames, for every Trends tool. Use :meth:`suggestions` for the topic entities.
        """
        self._require_payload()
        out: Dict[str, Dict[str, pd.DataFrame]] = {}
        if self.backend == "apify":
            item = self._hosted_keyword("relatedTopics")
            for kw in self.kw_list:
                out[kw] = _parse.related_topics_frames(_apify.ranked_list(item, "relatedTopics", kw, len(self.kw_list)))
            return out
        for kw, widget in self._per_keyword(self.related_topics_widget_list):
            ranked = (self._widget_get(self.RELATED_QUERIES_URL, widget).get("default") or {}).get("rankedList") or []
            out[kw] = _parse.related_topics_frames(ranked)
        return out

    def _per_keyword(self, widgets: List[Dict[str, Any]]) -> List[Tuple[str, Dict[str, Any]]]:
        pairs = []
        for w in widgets:
            suffix = w.get("id", "").rpartition("_")[2]
            if suffix.isdigit() and int(suffix) < len(self.kw_list):
                kw = self.kw_list[int(suffix)]
            else:
                try:
                    kw = w["request"]["restriction"]["complexKeywordsRestriction"]["keyword"][0]["value"]
                except (KeyError, IndexError, TypeError):
                    kw = self.kw_list[0] if len(self.kw_list) == 1 else ""
            pairs.append((kw, w))
        return pairs

    # ------------------------------------------------------------------ Trending Now

    def trending_now(self, geo: str = "US", hours: int = 24, max_rows: Optional[int] = None) -> pd.DataFrame:
        """Google's Trending Now list for a country (or ``US-CA`` style region), in Google's order.

        Columns: title, search_volume, increase_percentage, started, ended (UTC), active, trend_breakdown
        (related searches), categories, geo. ``hours``: 4, 24, 48 or 168. ``max_rows`` keeps the top N
        (with ``backend="apify"`` you pay only for those).
        """
        code = country_code(geo)
        if not code:
            raise ValueError(f"Unknown country {geo!r}: use a code like 'US' or 'GB' (or a pytrends name like 'united_states')")
        if hours not in TRENDING_HOURS:
            raise ValueError("hours must be 4, 24, 48 or 168")
        if self.backend == "apify":
            assert self.apify is not None
            items = self.apify.run(_apify.trending_input(code, hours, self.hl, max_rows or 0))
            rows = [i for i in items if i.get("dataType") == "trending"]
            errors = [i for i in items if i.get("dataType") == "error"]
            if not rows and errors:
                raise ResponseError(str(errors[0].get("error")))
            return _parse.trending_df(rows[:max_rows] if max_rows else rows)
        res = self.google.get(self.TRENDING_URL, {"geo": code, "hours": hours, "hl": self.hl}, kind="page")
        page_rows = _parse.parse_trending_page(res.text)
        if page_rows is None:
            raise ResponseError(f"Google Trends has no Trending Now list for {code} (or the page layout changed)", res)
        return _parse.trending_df(page_rows[:max_rows] if max_rows else page_rows)

    def trending_searches(self, pn: str = "united_states") -> pd.DataFrame:
        """pytrends-compatible: the current trending searches as a one-column DataFrame (column ``0``).

        pytrends' old endpoint is gone; this reads Google's Trending Now list (past 24 hours).
        ``pn`` takes pytrends' names (``"united_states"``, ``"japan"``) or a country code.
        """
        titles = self.trending_now(pn, 24)["title"].tolist()
        return pd.DataFrame(titles)

    def today_searches(self, pn: str = "US") -> pd.Series[Any]:
        """pytrends-compatible: today's trending searches as a Series of titles (Trending Now, past 24 hours)."""
        return pd.Series(self.trending_now(pn, 24)["title"].tolist(), name="query", dtype=object)

    def realtime_trending_searches(self, pn: str = "US", cat: str = "all", count: int = 300) -> pd.DataFrame:
        """pytrends-compatible: ``title`` and ``entityNames`` of the trends active in the past 4 hours.

        ``cat`` is ignored (Google's realtime categories are gone); filter :meth:`trending_now`'s ``categories`` instead.
        """
        df = self.trending_now(pn, 4).head(max(0, int(count)))
        return pd.DataFrame({"title": df["title"], "entityNames": df["trend_breakdown"]})

    # ------------------------------------------------------------------ helpers

    def suggestions(self, keyword: str) -> List[Dict[str, Any]]:
        """Google's topic suggestions for a keyword: ``[{"mid", "title", "type"}, ...]``.

        Always asks Google directly (one light request), whichever backend is set.
        """
        from urllib.parse import quote

        payload = self.google.get_json(self.SUGGESTIONS_URL + quote(keyword, safe=""), {"hl": self.hl, "tz": self.tz})
        return _parse.suggestions_list(payload)

    def categories(self) -> Dict[str, Any]:
        """Google's category tree (``{"name", "id", "children": [...]}``); use an ``id`` as ``cat``."""
        return self.google.get_json(self.CATEGORIES_URL, {"hl": self.hl, "tz": self.tz})

    # ------------------------------------------------------------------ gone from Google

    def top_charts(self, date: int, hl: str = "en-US", tz: int = 300, geo: str = "GLOBAL") -> pd.DataFrame:
        raise NotImplementedError("Google retired the Top Charts endpoint pytrends used; trending_now() is the closest live data.")

    def multirange_interest_over_time(self) -> pd.DataFrame:
        raise NotImplementedError("multirange_interest_over_time is not supported yet; call build_payload per time range.")

    def get_historical_interest(self, *args: Any, **kwargs: Any) -> pd.DataFrame:
        warnings.warn("get_historical_interest was deprecated in pytrends and is not supported", DeprecationWarning, stacklevel=2)
        raise NotImplementedError("Use timeframe='YYYY-MM-DDTHH YYYY-MM-DDTHH' (up to 7 days) for hourly data.")
