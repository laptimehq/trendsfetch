"""Re-records the test fixtures from the live services (maintainers only).

    uv run python scripts/record_fixtures.py             # Google only
    APIFY_TOKEN=... uv run python scripts/record_fixtures.py --apify   # also the hosted backend (~$0.01)

Tests replay these files, so after Google changes a payload, re-record and re-run the tests.
"""

from __future__ import annotations

import argparse
import logging
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tests")]

from cassette import FIXTURES, Recorder, mount  # noqa: E402

from trendsfetch import TrendReq  # noqa: E402


def trim_trending(url: str, text: str) -> str:
    """Trending Now pages are ~1 MB; keep only the script that holds the trend list."""
    if "/trending?" not in url:
        return text
    for m in re.finditer(r"AF_initDataCallback\(\{key:\s*'ds:\d+'[\s\S]*?\}\);", text):
        chunk = m.group(0)
        if '"' in chunk and "sideChannel" in chunk and len(chunk) > 2000:
            return f"<html><script>{chunk}</script></html>"
    return text


def coffee_us(tr: TrendReq) -> None:
    tr.build_payload(["coffee"], timeframe="today 12-m", geo="US")
    tr.interest_over_time()
    tr.interest_by_region()
    tr.interest_by_region(resolution="DMA", inc_geo_code=True)
    tr.related_queries()
    tr.related_topics()


def google_scenario(tr: TrendReq) -> None:
    coffee_us(tr)
    tr.interest_by_region(resolution="CITY")
    tr.build_payload(["coffee", "tea", "matcha"], timeframe="today 5-y")
    tr.interest_over_time()
    tr.interest_by_region(inc_geo_code=True)
    tr.suggestions("coffee")
    tr.trending_now("US", 24)


def hosted_scenario(tr: TrendReq) -> None:
    coffee_us(tr)
    tr.build_payload(["coffee", "tea"], timeframe="today 3-m")
    tr.interest_over_time()
    tr.interest_by_region(inc_geo_code=True)
    tr.related_queries()
    tr.trending_now("US", 4, max_rows=25)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--apify", action="store_true", help="also record the hosted backend (needs APIFY_TOKEN)")
    ap.add_argument("--skip-google", action="store_true")
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")

    if not args.skip_google:
        tr = TrendReq(tz=0, retries=3)
        rec = Recorder(trim_trending)
        mount(tr.google.session, rec)
        google_scenario(tr)
        rec.save(FIXTURES / "google.json")
        print("google:", len(rec.entries), "answers")

    if args.apify:
        ta = TrendReq(tz=0, backend="apify")
        rec_a = Recorder()
        assert ta.apify is not None
        mount(ta.apify.session, rec_a)
        hosted_scenario(ta)
        rec_a.save(FIXTURES / "apify.json")
        print("apify:", len(rec_a.entries), "runs")


if __name__ == "__main__":
    main()
