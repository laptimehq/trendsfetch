"""429 handling, pacing and errors, with a fake transport."""

from __future__ import annotations

from typing import List

import pytest
import requests
from requests.adapters import BaseAdapter

from trendsfetch import ResponseError, TooManyRequestsError, TrendReq
from trendsfetch._google import THROTTLE_WAIT, GoogleSession


class Scripted(BaseAdapter):
    """Answers with a scripted list of (status, body, set_nid)."""

    def __init__(self, script: List[tuple]) -> None:
        super().__init__()
        self.script = list(script)
        self.seen_cookies: List[str] = []

    def send(self, request, **kwargs):  # type: ignore[override]
        self.seen_cookies.append(request.headers.get("Cookie", ""))
        status, body, set_nid = self.script.pop(0)
        res = requests.Response()
        res.status_code = status
        res._content = body.encode()
        res.url = request.url
        res.request = request
        if set_nid:
            res.headers["Set-Cookie"] = "NID=abc; Path=/; Domain=.google.com"
            from requests.cookies import extract_cookies_to_jar

            class _Msg:
                def __init__(self, h):  # minimal stand-in for http.client.HTTPMessage
                    self._h = h

                def get_all(self, name, default=None):
                    return [self._h] if name.lower() == "set-cookie" else default

            class _Orig:
                def __init__(self, h):
                    self.msg = _Msg(h)

            class _Raw:
                def __init__(self, h):
                    self._original_response = _Orig(h)

            extract_cookies_to_jar(self._jar, request, _Raw(res.headers["Set-Cookie"]))  # type: ignore[attr-defined]
        return res

    def close(self) -> None:
        pass


def session_with(script: List[tuple], **kw) -> tuple:
    sleeps: List[float] = []
    gs = GoogleSession(min_interval=0, sleep=sleeps.append, **kw)
    ad = Scripted(script)
    ad._jar = gs.session.cookies  # type: ignore[attr-defined]
    gs.session.mount("https://", ad)
    return gs, ad, sleeps


def test_cookie_handshake_is_retried_once() -> None:
    gs, ad, sleeps = session_with([(429, "<html>", True), (200, ')]}\'\n{"widgets": []}', False)])
    assert gs.get_json("https://trends.google.com/trends/api/explore") == {"widgets": []}
    assert "NID=abc" in ad.seen_cookies[1]
    assert sleeps == []


def test_throttled_raises_with_advice() -> None:
    gs, _, _ = session_with([(429, "<html>", True), (429, "<html>", False)])
    with pytest.raises(TooManyRequestsError) as e:
        gs.get("https://trends.google.com/trends/api/explore")
    assert "backend='apify'" in str(e.value)
    assert e.value.response is not None and e.value.response.status_code == 429


def test_retries_wait_about_a_minute() -> None:
    gs, _, sleeps = session_with([(429, "x", True), (429, "x", False), (200, ")]}'\n{}", False)], retries=1)
    gs.get_json("https://trends.google.com/trends/api/explore")
    assert sleeps == [THROTTLE_WAIT]


def test_bad_request_message() -> None:
    gs, _, _ = session_with([(400, "bad", False)])
    with pytest.raises(ResponseError, match="rejected the request"):
        gs.get("https://trends.google.com/trends/api/widgetdata/multiline")


def test_pacing_sleeps_between_requests() -> None:
    sleeps: List[float] = []
    gs = GoogleSession(min_interval=1.0, sleep=sleeps.append)
    ad = Scripted([(200, "{}", False), (200, "{}", False)])
    ad._jar = gs.session.cookies  # type: ignore[attr-defined]
    gs.session.mount("https://", ad)
    gs.get("https://trends.google.com/a")
    gs.get("https://trends.google.com/b")
    assert len(sleeps) == 1 and 0.5 < sleeps[0] <= 1.0


def test_payload_validation() -> None:
    tr = TrendReq(min_interval=0)
    with pytest.raises(ValueError):
        tr.build_payload(["a", "b", "c", "d", "e", "f"])
    with pytest.raises(ValueError):
        tr.interest_over_time()
    with pytest.raises(ValueError):
        tr.build_payload(["a"], gprop="tiktok")


def test_one_proxy_only(caplog: pytest.LogCaptureFixture) -> None:
    tr = TrendReq(proxies=["http://a:1", "http://b:2"])
    assert tr.google.proxies == {"http": "http://a:1", "https": "http://a:1"}
    assert "does not rotate" in caplog.text


def test_apify_needs_token(monkeypatch: pytest.MonkeyPatch) -> None:
    from trendsfetch import ApifyError

    monkeypatch.delenv("APIFY_TOKEN", raising=False)
    with pytest.raises(ApifyError, match="APIFY_TOKEN"):
        TrendReq(backend="apify")
