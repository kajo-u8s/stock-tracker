import datetime as dt
import json

import pytest

import config
import rank_backtest as rb


@pytest.fixture
def report(tmp_path, monkeypatch):
    p = tmp_path / "rank_report.json"
    monkeypatch.setattr(config, "RANK_REPORT", str(p))
    monkeypatch.setattr(rb, "CACHE", str(tmp_path / "cache.json"))
    return p


def test_due_weekly(report):
    assert rb.report_due(7)
    report.write_text(json.dumps({"generated": "2026-12-22"}))
    assert not rb.report_due(7, dt.date(2026, 12, 28))
    assert rb.report_due(7, dt.date(2026, 12, 29))


def test_partial_download_keeps_old_report(report, monkeypatch):
    old = json.dumps({"generated": "2026-12-01", "n_stocks": 100})
    report.write_text(old)
    h = {"timestamps": [1], "adjclose": [1.0], "close": [1.0], "volume": [1]}
    monkeypatch.setattr(rb, "_pool_codes", lambda: [(str(i), "TW") for i in range(50)])
    monkeypatch.setattr(rb.src, "yahoo_history", lambda *a, **k: h)
    monkeypatch.setattr(rb.time, "sleep", lambda s: None)
    with pytest.raises(SystemExit):
        rb.load_universe()
    assert report.read_text() == old and not (report.parent / "cache.json").exists()
