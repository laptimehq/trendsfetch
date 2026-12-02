"""The hosted backend: runs the Google Trends Actor on Apify and returns its dataset items.

One call = one Actor run through Apify's ``run-sync-get-dataset-items`` endpoint
(it waits up to 300 s and returns the items). The Actor rotates IPs and retries
Google's 429s, which a single machine can't do. It is billed per keyword result
(see the README for the current price); the token comes from ``APIFY_TOKEN``.
"""

from __future__ import annotations

import os
from typing import Any, Dict, List, Mapping, Optional

import requests

from .exceptions import HOSTED_URL, ApifyError

ACTOR_ID = "laptime~google-trends-scraper"
API = "https://api.apify.com/v2"
SYNC_TIMEOUT_S = 300


class ApifyBackend:
    def __init__(
        self, token: Optional[str] = None, actor: str = ACTOR_ID, timeout: float = SYNC_TIMEOUT_S + 30, memory_mb: Optional[int] = None
    ) -> None:
        self.token = token or os.environ.get("APIFY_TOKEN") or ""
        if not self.token:
            raise ApifyError(
                "backend='apify' needs an Apify API token: set the APIFY_TOKEN environment variable "
                f"or pass apify_token=... (free account, token under Settings > API & Integrations): {HOSTED_URL}&utm_content=token"
            )
        self.actor = actor.replace("/", "~")
        self.timeout = timeout
        self.memory_mb = memory_mb
        self.session = requests.Session()
        self.session.headers.update({"Authorization": f"Bearer {self.token}", "User-Agent": "trendsfetch"})
        #: Run calls made, for the curious and for tests.
        self.runs = 0

    def run(self, actor_input: Mapping[str, Any]) -> List[Dict[str, Any]]:
        params: Dict[str, Any] = {"timeout": SYNC_TIMEOUT_S, "format": "json", "clean": "true"}
        if self.memory_mb:
            params["memory"] = self.memory_mb
        self.runs += 1
        try:
            res = self.session.post(
                f"{API}/acts/{self.actor}/run-sync-get-dataset-items", params=params, json=dict(actor_input), timeout=self.timeout
            )
        except requests.RequestException as exc:
            raise ApifyError(f"Could not reach api.apify.com: {exc}") from exc
        if res.status_code in (200, 201):
            items = res.json()
            if not isinstance(items, list):
                raise ApifyError("The Apify API returned something other than a list of items", res)
            return items
        raise ApifyError(_describe(res), res)


def _describe(res: requests.Response) -> str:
    try:
        err = (res.json() or {}).get("error") or {}
    except ValueError:
        err = {}
    detail = err.get("message") or res.text[:300]
    kind = err.get("type") or ""
    if res.status_code == 401:
        return "The Apify API rejected the token (HTTP 401). Check APIFY_TOKEN."
    if res.status_code == 402 or "limit" in kind or "credit" in detail.lower():
        return f"Apify refused the run: {detail} (out of credit or over a usage limit?)"
    if res.status_code == 408 or "timed-out" in kind or "timeout" in kind:
        return (
            "The hosted run did not finish within 300 s. Fewer keywords per call help, "
            "or start the Actor asynchronously with the apify-client package."
        )
    if res.status_code == 400 and "run-failed" in kind:
        return f"The hosted run failed: {detail}"
    return f"Apify API error (HTTP {res.status_code}): {detail}"


# ------------------------------------------------------------------ input mapping

PROPERTY_BY_GPROP = {
    "": "web",
    "web": "web",
    "images": "images",
    "news": "news",
    "youtube": "youtube",
    "froogle": "shopping",
    "shopping": "shopping",
}
LEVEL_BY_RESOLUTION = {"COUNTRY": "country", "REGION": "subregion", "DMA": "metro", "CITY": "city"}
PRESET_TIMES = {"now 1-H", "now 4-H", "now 1-d", "now 7-d", "today 1-m", "today 3-m", "today 12-m", "today 5-y", "all"}


def default_level(geo: str) -> str:
    """The region level Google's map shows by default for a location."""
    depth = len(geo.split("-")) if geo else 0
    if depth == 0:
        return "country"
    if depth == 1:
        return "subregion"
    if geo.startswith("US-") and depth == 2:
        return "metro"
    return "city"


def keyword_input(
    kw_list: List[str],
    *,
    geo: str,
    timeframe: str,
    cat: int,
    gprop: str,
    hl: str,
    tz: int,
    data_types: List[str],
    region_levels: List[str],
    low_volume: bool,
) -> Dict[str, Any]:
    time_field: Dict[str, Any] = {"timeRange": timeframe} if timeframe in PRESET_TIMES else {"customTimeRange": timeframe}
    return {
        "searchTerms": [", ".join(kw_list)] if len(kw_list) > 1 else list(kw_list),
        "isMultiple": len(kw_list) > 1,
        "geo": geo,
        **time_field,
        "category": str(cat or ""),
        "property": PROPERTY_BY_GPROP.get(gprop or "", "web"),
        "dataTypes": data_types,
        "regionLevels": region_levels,
        "includeLowVolumeRegions": bool(low_volume),
        "outputFormat": "nested",
        "language": hl,
        "timezone": int(tz),
        "telemetry": False,
    }


def trending_input(geo: str, hours: int, hl: str, max_rows: int = 0) -> Dict[str, Any]:
    return {
        "searchTerms": [],
        "trendingGeos": [geo],
        "trendingHours": str(hours),
        "trendingNews": False,
        "maxTrendingPerGeo": int(max_rows),
        "language": hl,
        "telemetry": False,
    }


# ------------------------------------------------------------------ output mapping (back to Google's shapes)


def keyword_item(items: List[Dict[str, Any]]) -> Dict[str, Any]:
    """The one keyword row of a run; raises when the run delivered an error row instead."""
    for it in items:
        if it.get("dataType") == "keyword":
            return it
    for it in items:
        if it.get("dataType") == "error":
            raise ApifyError(f"The hosted run could not load this query: {it.get('error')}")
    raise ApifyError("The hosted run returned no keyword result (was the input rejected?)")


def ranked_list(item: Mapping[str, Any], field: str, term: str, n_terms: int) -> List[Dict[str, Any]]:
    """Google's ``rankedList`` ([top, rising]) for one term, from the Actor's tagged lists."""

    def pick(rows: Any) -> List[Dict[str, Any]]:
        out = []
        for r in rows or []:
            if n_terms > 1 and r.get("term") != term:
                continue
            row = {k: v for k, v in r.items() if k not in ("term", "breakout")}
            if "topic" in row:  # Google's key order, so json_normalize gives pytrends' column order
                row = {"topic": row.pop("topic"), **row}
            out.append(row)
        return out

    return [{"rankedKeyword": pick(item.get(f"{field}_top"))}, {"rankedKeyword": pick(item.get(f"{field}_rising"))}]


REGION_FIELD = {"country": "interestBy", "subregion": "interestBySubregion", "metro": "interestByMetro", "city": "interestByCity"}


def geo_map(item: Mapping[str, Any], level: str) -> List[Dict[str, Any]]:
    rows = [dict(r) for r in item.get(REGION_FIELD[level]) or []]
    if level == "city":
        for r in rows:
            if not r.get("geoCode"):
                r.pop("geoCode", None)
    return rows
