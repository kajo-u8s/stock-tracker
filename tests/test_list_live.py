import datetime as dt

import list_live as L


def test_signal_is_last_day_of_previous_quarter():
    days = ["2026-12-30", "2026-12-31", "2027-01-04", "2027-01-05"]
    assert days[L.signal_index(days, "2027-02-10")] == "2026-12-31"
    assert days[L.signal_index(days[:2], "2027-01-04")] == "2026-12-31"      # 開盤前跑，當天還沒有資料
    assert L.quarter("2027-01-04") == "2027Q1" and L.quarter("2026-12-31") == "2026Q4"


def test_list_does_not_change_within_quarter(monkeypatch):
    old = [{"quarter": "2027Q1", "picks": [["2330", -0.01]]}]
    monkeypatch.setattr(L, "load", lambda: old)
    assert L.update(dt.date(2027, 3, 31)) is old
