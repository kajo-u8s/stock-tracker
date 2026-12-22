# -*- coding: utf-8 -*-
import datetime as dt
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


def test_today_always_dca_and_reminds_in_a_crash():
    calm = advice.for_today({"twii": {"close": [100.0] * 260 + [81.0]}})
    crash = advice.for_today({"twii": {"close": [100.0] * 260 + [79.0]}})
    assert calm["action"] == "定額照扣" and crash["action"] == "定額照扣，別停"
    assert "-21%" in crash["why"] and calm["mult"] == crash["mult"] == 1.0
    for empty in ({}, {"twii": {"close": [100.0, 50.0]}}):
        assert advice.for_today(empty)["action"] == "定額照扣"
