# -*- coding: utf-8 -*-
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import dashboard  # noqa: E402


def _fake():
    result = {"composite": 40.0, "band": "偏冷區", "action": "市場在怕。", "band_reason": "panic",
              "advice": {"action": "定額照扣", "why": "沒有訊號。", "rule": None, "mult": 1.0},
              "pillars": [{"key": "fear", "name": "恐慌與情緒", "score": 58, "weight": 16, "light": "green", "n": 1},
                          {"key": "trend", "name": "趨勢", "score": 55, "weight": 0, "light": "amber", "n": 1}],
              "n_indicators": 1}
    inds = [{"key": "vix", "name": "VIX", "category": "fear", "score": 60, "light": "green",
             "value_display": "17.4", "note": "n", "series": [1, 2, 3]}]
    meta = {"generated_at": "2026-12-20 08:00"}
    return result, inds, meta


def test_home_leads_with_advice():
    r, i, m = _fake()
    html = dashboard.render(r, i, [], m)
    assert 'id="low"' not in html                    # 沒有大盤資料就只剩照扣
    r["low"] = {"dd": -0.2239, "peak": "2026-10-06", "etf": []}
    html = dashboard.render(r, i, [], m)
    assert html.index("<h2>市場溫度") < html.index('id="low"') < html.index("定額照扣") < html.index('id="me"')


def test_home_has_no_pillar_cards_or_multiplier():
    r, i, m = _fake()
    html = dashboard.render(r, i, [], m)
    assert 'id="sec-fear"' not in html
    assert "倍數" not in html and "加碼" not in html.split("<script>const DASH")[0]


def test_home_keeps_dash_keys():
    r, i, m = _fake()
    html = dashboard.render(r, i, [], m)
    d = json.loads(re.search(r"const DASH=(\{.*?\});</script>", html).group(1))
    for k in ("composite", "band", "band_reason", "advice", "indicators", "score_history"):
        assert k in d
    assert re.search(r"<h2>市場溫度 \d+(\.\d+)?</h2><p>", html)   # 網站 patch_site / 盤前方向依賴


def test_details_has_pillars():
    r, i, m = _fake()
    html = dashboard.render_details(r, i, m)
    assert 'id="sec-fear"' in html
    assert "回測看不出預測力" in html


def test_home_shows_claim_of_the_week_and_mine():
    r, i, m = _fake()
    a = {"id": "us", "q": "美股漲台股就會漲？", "v": "成立", "a": "開高機率 88%。"}
    b = {"id": "ma20", "q": "跌破月線就該賣？", "v": "不成立", "a": "照做每年 4.8%。"}
    r["claims"], r["claim"] = [a, b], b
    h = dashboard.render(r, i, [], m)
    assert h.index("跌破月線就該賣？") < h.index("美股漲台股就會漲？")          # 本週那題排第一
    assert h.count("<details open>") == 1 and "照做每年 4.8%。" in h


def test_home_is_short_and_thermometer_moved_to_details():
    r, i, m = _fake()
    home = dashboard.render(r, i, [], m)
    for gone in ('id="gauge"', 'id="score-hist"', 'href="perspectives.html" style', "echarts@"):
        assert gone not in home, gone
    assert 'href="details.html"' in home and 'class="verdict"' in home      # 網站靠 verdict 認首頁
    d = dashboard.render_details(r, i, m, score_history=[["2026-12-19", 50], ["2026-12-20", 52]])
    assert 'id="gauge"' in d and 'id="score-hist"' in d and "echarts@" in d
    assert "資料來源" in d and '"score_history": [["2026-12-19", 50]' in d


def test_talk_lists_stocks_as_rows():
    mono = ["今天大盤 50 分。看看就好。", "風口：現在錢在追AI。盯的名單：廣積 8050（20日+47%）。漲多的題材，追之前先想想自己是第幾棒。",
            "翻便宜貨的：百和 9938（PB 0.70）。便宜是安全邊際不是保證上漲，抱得住再買。", "以上是碎念不是明牌。"]
    persp = [{}, {"picks": [{"name": "廣積", "code": "8050", "why": "20日+47%"}]},
             {"picks": [{"name": "百和", "code": "9938", "why": "PB 0.70（全市場中位數的 0.5 倍）　殖利率為大盤 2.5 倍・法人5日+9張"}]}, {}]
    h = dashboard.talk_html(mono, persp)
    assert h.count('class="pk"') == 2 and "盯的名單" not in h and "明牌" not in h
    assert "PB 0.70・法人5日+9張" in h and "殖利率" not in h
