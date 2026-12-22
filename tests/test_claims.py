import datetime as dt

import claims
import claims_page as cp
import market_data
import mine


def test_judges():
    assert claims.judge_strategy(.01, .01, .01) == "成立"
    assert claims.judge_strategy(.01, -.01, .03) == "不穩定"
    assert claims.judge_strategy(-.01, .01, -.03) == "不成立"
    hi, lo = [.05, .06] * 20, [.01, .0] * 20
    assert claims.judge_diff(hi, lo) == "成立" and claims.judge_diff(lo, hi) == "不成立"
    assert claims.judge_diff([.3, -.2] * 6, [.29, -.23] * 6) == "分不清是不是運氣"
    assert claims.judge_rate([1] * 90 + [0] * 10, .5) == "成立"
    assert claims.judge_rate([1] * 50 + [0] * 50, .4) == "不成立"      # 後半段全錯


def test_ma_strategy_trades_one_day_late():
    px = [100.0] * 70 + [90.0] + [90.0] * 10
    r = claims.ma_strategy(px, lambda i: px[i] >= 100)
    assert abs(r["mdd"] + .1) < .003      # 暴跌當天逃不掉


def test_text_follows_numbers():
    base = {"list": .05, "base": .17, "mdd": -.41, "base_mdd": -.34, "trades": 9, "verdict": "不成立", "period": "x"}
    assert "連少跌都沒做到" in cp.build({"ma20": base}, None, None)[0]["more"]
    assert "代價是少賺很多" in cp.build({"ma20": {**base, "mdd": -.2}}, None, None)[0]["more"]
    assert cp.build(None, None, None) == [] and cp.featured([]) is None
    items = [{"id": i} for i in range(3)]
    assert cp.featured(items, dt.date(2026, 12, 21)) == cp.featured(items, dt.date(2026, 12, 27))


def test_compact_and_weeks():
    assert market_data.compact([None, 2.0, 1.0, 1.5]) == [1, "2000,1000,1500"]
    assert market_data.compact([None]) is None
    assert market_data.week_ends(["2026-12-17", "2026-12-18", "2026-12-21"]) == ["2026-12-18", "2026-12-21"]


def test_mine_page_keeps_data_local():
    h = mine.page()
    assert "不會上傳" in h and 'http-equiv="refresh"' not in h and "prices.json" in h
