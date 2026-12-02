from __future__ import annotations

import pytest
from cassette import FIXTURES, Replayer, mount

from trendsfetch import cli
from trendsfetch.request import TrendReq


@pytest.fixture(autouse=True)
def replay(monkeypatch: pytest.MonkeyPatch) -> None:
    real_init = TrendReq.__init__

    def init(self: TrendReq, *a, **kw) -> None:  # type: ignore[no-untyped-def]
        kw["min_interval"] = 0
        real_init(self, *a, **kw)
        mount(self.google.session, Replayer(FIXTURES / "google.json"))

    monkeypatch.setattr(TrendReq, "__init__", init)


def test_csv(capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["coffee", "--geo", "US", "--timeframe", "today 12-m", "--csv"]) == 0
    out = capsys.readouterr().out.splitlines()
    assert out[0] == "date,coffee,isPartial" and len(out) > 50


def test_related_json(capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["coffee", "--geo", "US", "--related", "--json"]) == 0
    assert '"list":"rising"' in capsys.readouterr().out


def test_error_exit_code(capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["a,b,c,d,e,f"]) == 1
    assert "at most 5" in capsys.readouterr().err
