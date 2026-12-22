import dashboard
import sources
import stock


def _shared(net5, vol, code="1"):
    return {"valuation": {"stocks": {code: {"name": "x", "pb": 1.0, "close": 10.0}}, "median_pb": 1.0},
            "net5": {code: net5}, "margin": {code: {"margin_prev": 100, "margin_today": 100}},
            "dayohlc": {code: {"open": 10, "high": 11, "low": 9, "close": 10, "change": 0, "vol": vol}}}


def test_institutional_adjustment_scales_with_volume():
    big = stock.compute_lite("1", 50, _shared(-3_000_000, 30_000_000))["chips"]
    small = stock.compute_lite("1", 50, _shared(-3_000_000, 1_000_000))["chips"]
    assert big == 49 and small == 38


def test_today_close_not_counted_twice():
    o = {"open": 10, "high": 11, "low": 9, "close": 11, "change": 1}
    hist = [10.0] * 11 + [11.0]
    assert stock._lite_tech(o, hist) == stock._lite_tech(o, hist[:-1])


def test_tpex_table_rejects_other_dates(monkeypatch):
    class R:
        def json(self):
            return {"date": "20261217", "tables": [{"data": [["6488"] + ["1"] * 23]}]}
    monkeypatch.setattr(sources, "_get", lambda *a, **k: R())
    assert sources.tpex_t86("20261218") == {}
    assert sources.tpex_t86("20261217")["6488"]["foreign"] == 1.0


def test_score_note_states_parts_and_share():
    r = {"pillars": [{"name": "恐慌", "score": 59, "weight": 16}, {"name": "籌碼", "score": 51, "weight": 28},
                     {"name": "總經", "score": 41, "weight": 12}, {"name": "趨勢", "score": 55, "weight": 0}],
         "rank_pct": 71, "rank_n": 160}
    t = dashboard._score_note(r)
    assert "籌碼 51（占 50%）" in t and "趨勢" not in t and "約 71%" in t


def test_percentiles_handle_ties_and_missing():
    assert stock.percentiles([10, None, 20, 20, 30]) == [12, None, 50, 50, 88]
    assert stock.percentiles([None]) == [None]


def test_since_counts_from_entry_close_not_signal():
    day = 86400
    h = {"timestamps": [day * 20000 + 3600, day * 20001 + 3600, day * 20002 + 3600], "adjclose": [100.0, 110.0, 121.0]}
    sig = stock.dt.datetime.fromtimestamp(day * 20000, stock.dt.timezone.utc).date().isoformat()
    assert abs(stock._since(h, sig) - 0.1) < 1e-9
    assert stock._since({"timestamps": h["timestamps"][:1], "adjclose": [100.0]}, sig) is None
