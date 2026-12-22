# -*- coding: utf-8 -*-
import datetime as dt
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import advice  # noqa: E402


def test_triggered_deep_dd():
    assert advice.triggered("deep_dd", -0.21, 50)
    assert not advice.triggered("deep_dd", -0.19, 50)
    assert not advice.triggered("deep_dd", None, 50)


def test_triggered_hot_score():
    assert advice.triggered("hot_score", 0, 70)
    assert not advice.triggered("hot_score", 0, 69.9)
    assert not advice.triggered("hot_score", 0, None)


def _closes(n, start=dt.date(2020, 1, 1)):
    return [(start + dt.timedelta(days=i), 100.0 + i) for i in range(n)]


def test_dd_by_month_needs_252():
    c = _closes(251)
    keys = sorted({(d.year, d.month) for d, _ in c})
    assert advice.dd_by_month(c, keys) == {}
    c = _closes(260)
    keys = sorted({(d.year, d.month) for d, _ in c})
    out = advice.dd_by_month(c, keys)
    last = keys[-1]
    assert last in out
    # 單調上漲 → 每月第一天都在前 252 日最高之下或等於（距高點 ≤ 0）
    assert out[last] <= 0


def _price_map(n=24):
    m = {}
    for i in range(n):
        y, mo = 2020 + i // 12, i % 12 + 1
        m[(y, mo)] = (0, dt.date(y, mo, 1), 100.0 * (1 + 0.01 * i) * (0.8 if i % 5 == 0 else 1))
    return m


def test_evaluate_rule_never_triggers_equals_dca():
    from strategy_backtest import simulate
    pm = _price_map()
    keys = sorted(pm)
    r = advice.evaluate_rule(keys, pm, set(), simulate)
    assert r["n_trigger"] == 0
    assert abs(r["irr_rule"] - r["irr_dca"]) < 1e-9


def _ev(rule, dca, n=3):
    return {"irr_rule": rule, "irr_dca": dca, "h1_rule": rule, "h1_dca": dca,
            "h2_rule": rule, "h2_dca": dca, "n_trigger": n}


def test_adopt_requires_all():
    good = _ev(0.12, 0.10)
    bad = dict(good, h2_rule=0.05)
    assert advice.adopt({"A": good, "B": good})
    assert not advice.adopt({"A": good, "B": bad})
    assert not advice.adopt({"A": _ev(0.1, 0.1, 0), "B": _ev(0.1, 0.1, 0)})
    assert not advice.adopt({"A": dict(good, irr_rule=None), "B": good})


def test_pillar_verdict_both_negative_drops():
    keys = [(2018 + i // 12, i % 12 + 1) for i in range(60)]
    twii = {k: (0, None, 100.0 + i) for i, k in enumerate(keys)}   # 線性漲 → 未來 6 月報酬隨時間遞減
    hist = {k: {"fear": float(i), "trend": 100.0 - i, "chips": 50.0}   # fear 遞增（IC<0）、trend 遞減（IC>0）
            for i, k in enumerate(keys)}
    v = advice.pillar_verdicts(hist, twii, horizon=6)
    assert v["fear"]["ic1"] < 0 and v["fear"]["ic2"] < 0 and v["fear"]["keep"] is False
    assert v["trend"]["keep"] is True
    assert v["chips"]["verified"] is False and v["chips"]["keep"] is True


def test_pillar_verdict_rule():
    assert advice._keep(-0.1, -0.2) is False
    assert advice._keep(-0.1, 0.05) is True
    assert advice._keep(None, -0.3) is True


def test_today_advice_default():
    a = advice.today_advice(-0.3, 20, [])
    assert a["action"] == "定額照扣" and a["mult"] == 1.0 and a["rule"] is None


def test_today_advice_triggered():
    a = advice.today_advice(-0.25, 20, ["deep_dd"])
    assert a["mult"] == 2.0 and a["rule"] == "deep_dd"
    assert "多買" in a["action"]


def test_load_adopted_missing_file(tmp_path):
    assert advice.load_adopted(str(tmp_path / "nope.json")) == []
    p = tmp_path / "bad.json"
    p.write_text("{oops", encoding="utf-8")
    assert advice.load_adopted(str(p)) == []


def _yh(closes, last="2026-12-22"):
    """每天一筆、最後一天是 last 的假指數。"""
    import datetime as dt
    end = dt.datetime.fromisoformat(last + "T01:00:00+00:00").timestamp()
    n = len(closes)
    return {"twii": {"close": closes, "timestamps": [end - 86400 * (n - 1 - i) for i in range(n)]}}


def _adopted(tmp_path):
    p = tmp_path / "a.json"
    ev = {"n_trigger": 6, "n_h1": 6, "n_h2": 0}
    p.write_text(json.dumps({"rules": {"deep_dd": {"adopted": True, "assets": {"0050.TW": ev}},
                                       "hot_score": {"adopted": False, "assets": {}}}}), encoding="utf-8")
    return str(p)


def test_live_rule_decides_on_first_trading_day_like_the_backtest(tmp_path):
    p = _adopted(tmp_path)
    # 12/1 只跌 16%，月中才跌到 −30%：回測不會觸發，網站也不能觸發
    mid = [100.0] * 279 + [84.0] * 10 + [70.0] * 12
    a = advice.for_today(_yh(mid), {}, p)
    assert a["mult"] == 1.0 and "12/1" in a["why"] and "-16.0%" in a["why"]
    # 12/1 已跌 30%，月中彈回來：整個月維持同一個判斷
    early = [100.0] * 279 + [70.0] * 1 + [90.0] * 21
    b = advice.for_today(_yh(early), {}, p)
    assert b["mult"] == 2.0 and "後半段一次也沒有" in b["why"]


def test_for_today_missing_data(tmp_path):
    p = _adopted(tmp_path)
    assert advice.for_today({}, {}, p)["mult"] == 1.0
    assert advice.for_today(_yh([100.0] * 100), {}, p)["mult"] == 1.0
    assert advice.for_today(_yh([100.0] * 270 + [70.0] * 31), {}, str(tmp_path / "none.json"))["mult"] == 1.0
