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
    r = {"code": "1101", "name": "x", "price": 80.0, "dd": -0.2, "vol": 0.6, "mom20": 0.05, "net5": 5000,
         "score": 50.0, "components": [("個股趨勢", 40, 25, "d")]}
    hist = {"close": [100.0] * 251 + [80.0], "adjclose": [100.0] * 251 + [80.0]}
    f = rec_report.facts(r, hist, {"yoy": -12.0})
    txt = "".join(rec_report.risks(r, f))
    for w in ("並不在高點附近", "50 日均線", "200 日均線", "少 12%"):
        assert w in txt
    h = rec_report.stock_html(1, 1, r, hist, None, str)
    assert 'id="s1101"' in h and "5 張" in h


def _rank(ex, win):
    row = {"start": "2023-01-16", "n_indep": 7, "pick": 0.1, "bench": 0.1 - ex, "excess": ex, "win": win, "worst": -0.5}
    return {"rows": [dict(row, hold=h) for h in (120, 250)], "n_stocks": 600, "topn": 8, "generated": "2026-12-22"}


def test_conclusion_wording_follows_the_numbers():
    def text(ex, win):
        return rec_report.logic_html([], {}, _rank(ex, win), {}, str)
    assert "靠少數幾次大贏" in text(0.01, 0.44)
    assert "靠少數幾次大贏" not in text(-0.02, 0.44) and "平均比 0050 少" in text(-0.02, 0.44)
    assert "但只有" not in text(0.03, 0.6)
