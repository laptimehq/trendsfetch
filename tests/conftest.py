from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))

from cassette import FIXTURES, Replayer, mount  # noqa: E402

from trendsfetch import TrendReq  # noqa: E402


@pytest.fixture
def google() -> TrendReq:
    """A TrendReq whose Google requests are answered from tests/fixtures/google.json."""
    tr = TrendReq(tz=0, min_interval=0)
    mount(tr.google.session, Replayer(FIXTURES / "google.json"))
    return tr


@pytest.fixture
def hosted() -> TrendReq:
    """A TrendReq(backend="apify") whose API calls are answered from tests/fixtures/apify.json."""
    tr = TrendReq(tz=0, min_interval=0, backend="apify", apify_token="test-token")
    assert tr.apify is not None
    mount(tr.apify.session, Replayer(FIXTURES / "apify.json"))
    return tr
