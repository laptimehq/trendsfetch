"""Command line: ``trendsfetch "coffee,tea" --geo US --csv``."""

from __future__ import annotations

import argparse
import json
import sys
from typing import List, Optional

import pandas as pd

from . import __version__
from .exceptions import TrendsFetchError
from .request import TrendReq


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="trendsfetch",
        description="Google Trends from the command line: interest over time (default), by region, related queries, Trending Now.",
    )
    p.add_argument("keywords", nargs="?", help='up to 5 comma-separated keywords, e.g. "coffee,tea"')
    p.add_argument("--geo", default="", help="location code: US, GB, US-CA (default: worldwide)")
    p.add_argument("--timeframe", "-t", default="today 12-m", help='e.g. "today 12-m" (default), "now 7-d", "2024-01-01 2024-06-30"')
    p.add_argument("--cat", type=int, default=0, help="category id (default 0 = all)")
    p.add_argument("--gprop", default="", choices=["", "images", "news", "youtube", "froogle"], help="search property (default web)")
    what = p.add_mutually_exclusive_group()
    what.add_argument("--regions", nargs="?", const="COUNTRY", metavar="RESOLUTION", help="interest by region (COUNTRY, REGION, DMA, CITY)")
    what.add_argument("--related", action="store_true", help="related queries (top and rising)")
    what.add_argument("--trending", metavar="GEO", help="Trending Now list for a country, e.g. US")
    what.add_argument("--suggest", action="store_true", help="topic suggestions for the keyword")
    p.add_argument("--hours", type=int, default=24, choices=[4, 24, 48, 168], help="Trending Now window (default 24)")
    fmt = p.add_mutually_exclusive_group()
    fmt.add_argument("--csv", action="store_true", help="CSV to stdout")
    fmt.add_argument("--json", action="store_true", help="JSON to stdout")
    p.add_argument("--backend", default="google", choices=["google", "apify"], help="apify = hosted run (needs APIFY_TOKEN)")
    p.add_argument("--hl", default="en-US")
    p.add_argument("--tz", type=int, default=0, help="minutes west of UTC (default 0)")
    p.add_argument("--retries", type=int, default=1, help="wait and retry this often on HTTP 429 (default 1)")
    p.add_argument("--version", action="version", version=f"trendsfetch {__version__}")
    return p


def _emit(df: pd.DataFrame, args: argparse.Namespace) -> None:
    if args.csv:
        df.to_csv(sys.stdout)
    elif args.json:
        sys.stdout.write(df.reset_index().to_json(orient="records", date_format="iso", force_ascii=False) + "\n")
    else:
        with pd.option_context("display.max_rows", 200, "display.width", 200):
            print(df.to_string())


def main(argv: Optional[List[str]] = None) -> int:
    args = _parser().parse_args(argv)
    try:
        tr = TrendReq(hl=args.hl, tz=args.tz, retries=args.retries, backend=args.backend)
        if args.trending:
            _emit(tr.trending_now(args.trending, args.hours), args)
            return 0
        if not args.keywords:
            _parser().error("give keywords, or --trending GEO")
        kws = [k.strip() for k in args.keywords.split(",") if k.strip()]
        if args.suggest:
            out = [s for k in kws for s in tr.suggestions(k)]
            if args.json:
                print(json.dumps(out, ensure_ascii=False))
            else:
                _emit(pd.DataFrame(out), args)
            return 0
        tr.build_payload(kws, cat=args.cat, timeframe=args.timeframe, geo=args.geo, gprop=args.gprop)
        if args.regions:
            _emit(tr.interest_by_region(resolution=args.regions, inc_geo_code=True), args)
        elif args.related:
            frames = []
            for kw, lists in tr.related_queries().items():
                for kind, df in lists.items():
                    if df is not None:
                        frames.append(df.assign(keyword=kw, list=kind)[["keyword", "list", "query", "value"]])
            _emit(pd.concat(frames, ignore_index=True) if frames else pd.DataFrame(), args)
        else:
            _emit(tr.interest_over_time(), args)
        return 0
    except (TrendsFetchError, ValueError) as exc:
        print(f"trendsfetch: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
