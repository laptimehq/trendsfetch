"""Record and replay HTTP answers for tests (no extra dependencies).

A cassette is a JSON file: a list of ``{"method", "url", "body"?, "status", "text"}``. Replay matches on method,
full URL and (for POSTs) the JSON body, so a test sends exactly the requests that were recorded.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

import requests
from requests.adapters import BaseAdapter, HTTPAdapter

FIXTURES = Path(__file__).parent / "fixtures"


def _key(method: str, url: str, body: Optional[bytes]) -> str:
    b = ""
    if body:
        try:
            b = json.dumps(json.loads(body), sort_keys=True)
        except ValueError:
            b = body.decode("utf-8", "replace") if isinstance(body, bytes) else str(body)
    return f"{method} {url} {b}"


class Recorder(HTTPAdapter):
    def __init__(self, trim=None) -> None:
        super().__init__()
        self.entries: List[Dict[str, Any]] = []
        self.trim = trim

    def send(self, request, **kwargs):  # type: ignore[override]
        res = super().send(request, **kwargs)
        if res.status_code == 200 or res.status_code == 201:
            text = res.text
            if self.trim:
                text = self.trim(request.url, text)
            body = request.body
            if isinstance(body, bytes):
                body = body.decode()
            self.entries.append(
                {
                    "method": request.method,
                    "url": request.url,
                    "body": json.loads(body) if body else None,
                    "status": res.status_code,
                    "text": text,
                }
            )
        return res

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(self.entries, ensure_ascii=False, indent=1) + "\n")


class Replayer(BaseAdapter):
    def __init__(self, path: Path) -> None:
        super().__init__()
        self.entries = json.loads(path.read_text())
        self.by_key = {
            _key(e["method"], e["url"], json.dumps(e["body"]).encode() if e["body"] is not None else None): e for e in self.entries
        }
        self.calls: List[str] = []

    def send(self, request, **kwargs):  # type: ignore[override]
        body = request.body.encode() if isinstance(request.body, str) else request.body
        key = _key(request.method, request.url, body)
        self.calls.append(request.url)
        e = self.by_key.get(key)
        res = requests.Response()
        res.request = request
        res.url = request.url
        if e is None:
            res.status_code = 599
            res._content = f"no recorded answer for {key[:300]}".encode()
            return res
        res.status_code = e["status"]
        res._content = e["text"].encode()
        res.encoding = "utf-8"
        return res

    def close(self) -> None:
        pass


def mount(session: requests.Session, adapter: BaseAdapter) -> None:
    session.mount("https://", adapter)
