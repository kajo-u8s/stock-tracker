import rec_report
import rec_tracker


def _row(date, r, b):
    return {"date": date, "code": "1101", "name": "x", "ret20": r, "bench20": b}


def test_missing_benchmark_and_weekend_rows_are_not_counted():
    t = rec_tracker.track_summary([
        _row("2026-12-10", "0.10", "0.02"), _row("2026-12-11", "0.50", ""),
        _row("2026-12-12", "0.50", "0.01"), _row("2026-11-20", "-0.1", "0.0")])
    assert t["new"]["n"] == 1 and abs(t["new"]["ret"] - 0.10) < 1e-9
    assert t["old"]["n"] == 1 and t["old"]["win"] == 0


def test_second_run_same_day_does_not_append(tmp_path, monkeypatch):
    monkeypatch.setattr(rec_tracker, "REC_CSV", str(tmp_path / "r.csv"))

    class D(rec_tracker.dt.date):
        @classmethod
        def today(cls):
            return cls(2026, 12, 22)
    monkeypatch.setattr(rec_tracker.dt, "date", D)
    assert rec_tracker.save_today([{"code": "1101"}]) == 1
    assert rec_tracker.save_today([{"code": "2330"}]) == 0


def test_stock_report_flags_far_from_high_and_weak_trend():
    r = {"code": "1101", "name": "x", "price": 80.0, "dd": -0.2, "near": -0.03, "vol": 0.6, "mom20": 0.05, "net5": 5000,
         "score": 50.0, "components": [("個股趨勢", 40, 25, "d")]}
    hist = {"close": [100.0] * 251 + [80.0], "adjclose": [100.0] * 251 + [80.0]}
    f = rec_report.facts(r, hist, {"yoy": -12.0})
    txt = "".join(rec_report.risks(r, f))
    for w in ("離一年高點還有", "50 日均線", "200 日均線", "少 12%"):
        assert w in txt
    h = rec_report.stock_html(1, 1, r, hist, None, str)
    assert 'id="s1101"' in h and "進場分數" not in h


def test_exam_wording_follows_the_result():
    e = {"start": "a", "end": "b", "quarters": 52, "win6m": .6, "avg6m": {"list": .08, "pool": .04, "b0050": .05},
         "cagr": {"list": .13, "b0050": .08}, "mdd": {"list": -.345, "b0050": -.338}, "pass": [True, True, False]}
    t = rec_report.logic_html([], e, {}, [], str)
    assert "只過了 2 條，<b>不及格</b>" in t and "沒過" in t
    log = [{"quarter": "2026Q4", "counted": False, "picks": []}]
    assert "正式紀錄從 2027" in rec_report.logic_html([], e, {}, log, str)
