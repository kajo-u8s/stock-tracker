# -*- coding: utf-8 -*-
"""名單報告：rec_backtest.html（怎麼選、過去準不準）＋ rec_stocks.html（每檔報告）。

每檔報告全部由規則從資料產生，不寫看法；只描述狀況與「名單條件」是否還成立，不給買賣指示。
"""
from __future__ import annotations

import json
import os
from typing import Dict, List, Optional

import analytics as A
import config as cfg
import rec_tracker
import sources as src
import stock
import theme_log

COST = 0.006          # 台股來回手續費＋交易稅，約略值
HOLD_NAME = {20: "約 1 個月", 60: "約 3 個月", 120: "約 6 個月", 250: "約 1 年"}


def _p(v: Optional[float], d: int = 1) -> str:
    return "—" if v is None else "%+.*f%%" % (d, v * 100)


def _lot(shares: float) -> str:
    return "{:,.0f} 張".format(shares / 1000)


def _load(path: str) -> Optional[Dict]:
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def _fundamentals() -> Dict:
    """月營收年增（網站的 Actions 每天抓好放在 fundamentals.json）；拿不到就不顯示。"""
    try:
        return src._get(cfg.SITE_URL + "fundamentals.json", retries=2).json().get("rows") or {}
    except Exception:                                   # noqa: BLE001
        return {}


def _card(title: str, inner: str, extra: str = "") -> str:
    return ('<div class="card" style="margin:12px 0"%s><h2 style="font-size:16px;margin-bottom:8px">%s</h2>'
            '<div style="font-size:14px;line-height:1.75">%s</div></div>' % (extra, title, inner))


def _table(head: List[str], rows: List[List[str]]) -> str:
    th = "".join('<th style="text-align:%s;padding:6px 4px;white-space:nowrap">%s</th>'
                 % ("left" if i == 0 else "right", h) for i, h in enumerate(head))
    tr = "".join('<tr style="border-top:1px solid #dbe4ee">%s</tr>' % "".join(
        '<td style="text-align:%s;padding:6px 4px">%s</td>' % ("left" if i == 0 else "right", c)
        for i, c in enumerate(r)) for r in rows)
    return ('<div style="overflow-x:auto"><table style="width:100%%;border-collapse:collapse;font-size:13px">'
            '<thead><tr style="color:#5f7183">%s</tr></thead><tbody>%s</tbody></table></div>' % (th, tr))


# ---------------- 名單邏輯報告 ----------------
def logic_html(recs: List[Dict], funnel: Dict, rank: Optional[Dict], track: Dict, esc) -> str:
    out = ['<h1>名單怎麼選、過去準不準</h1><div class="muted">長線強勢股名單的完整說明・非投資建議</div>']
    by = {r["hold"]: r for r in (rank or {}).get("rows", [])}
    if 120 in by and 250 in by:
        a, b = by[120], by[250]
        lucky = a["excess"] > 0 and a["win"] < 0.5      # 平均贏、但多數時候輸
        out.append(_card("先講結論", (
            '持有約 6 個月，名單平均比 0050 %s <b>%.1f%%</b>，%s <b>%.0f%%</b> 的時候贏%s。持有滿一年平均%s 0050 <b>%.1f%%</b>。'
            '證據還不足以說這份名單真的比較好，<b>核心部位放 0050 就夠了</b>。')
            % ("多" if a["excess"] >= 0 else "少", abs(a["excess"]) * 100,
               "但只有" if lucky else "有", a["win"] * 100, "，等於靠少數幾次大贏拉高平均" if lucky else "",
               "贏" if b["excess"] >= 0 else "輸", abs(b["excess"]) * 100)))

    f = funnel or {}
    n = lambda k: (" → 剩 <b>%s</b> 檔" % "{:,}".format(f[k])) if f.get(k) else ""   # noqa: E731
    out.append(_card("怎麼選出來的", (
        '<ol style="margin:0;padding-left:20px">'
        '<li>從全市場%s上市櫃股票開始。</li>'
        '<li>要有題材分類、股價 %d 元以上、融資餘額 %s 張以上（代表買賣夠熱絡），'
        '而且外資、投信近 5 日合計買超%s。</li>'
        '<li>近 20 日漲跌在 %+.0f%% 到 %+.0f%% 之間，年化波動不超過 %.0f%%，避開短線過熱、正在崩跌和太劇烈的%s。</li>'
        '<li>剩下的按「<b>離一年最高收盤價多近</b>」排序，取前 %d 檔。</li></ol>'
        '<div class="muted" style="margin-top:8px">「進場分數」和「今日風口」只供參考，不影響名單，'
        '所以分數偏低的股票也可能排在前面。大盤大跌時，前幾名也可能離高點有一段距離。</div>')
        % (" {:,} 檔".format(f["universe"]) if f.get("universe") else "", cfg.STOCK_TOP_MIN_PRICE,
           "{:,}".format(cfg.STOCK_TOP_MIN_MARGIN), n("pool"), cfg.STOCK_TOP_MIN_MOM20 * 100,
           cfg.STOCK_TOP_MAX_MOM20 * 100, cfg.STOCK_TOP_MAX_VOL * 100, n("ok"), cfg.STOCK_TOP_N)))
    out.append(_card("為什麼看「離高點多近」", (
        '我們測過短期動能、半年動能、一年動能、低波動和離高點距離。離高點近的股票，之後表現相對較好，'
        '而且前半段和後半段都成立。波動度的關聯也差不多明顯，但只挑低波動的股票，大漲時會遠遠落後 0050。幾個動能指標則弱到分不清是不是運氣。'
        '不過關聯不高，只能略微提高機會，不能預測個別股票。')))

    if by:
        rows = [[HOLD_NAME.get(h, "%d 日" % h), _p(r["pick"]), _p(r["bench"]),
                 "<b>%s</b>" % _p(r["excess"]), _p(r["excess"] - COST), "%.0f%%" % (r["win"] * 100),
                 "%d" % r["n_indep"]] for h, r in sorted(by.items())]
        r = by.get(120) or next(iter(by.values()))
        out.append(_card("過去的成績", _table(
            ["持有", "名單", "0050", "差距", "扣成本後", "贏的比例", "獨立樣本"], rows) + (
            '<div class="muted" style="margin-top:8px">做法：從 %s 起每 5 個交易日，只用當時看得到的股價選 %d 檔，'
            '再看之後的報酬，股票池 %s 檔。「獨立樣本」是期間不重疊的次數，6 個月只有 %d 次，'
            '所以差距很可能只是運氣。6 個月最差的一次輸 0050 %.0f 個百分點。回測更新於 %s。</div>')
            % (r["start"], rank.get("topn", 8), "{:,}".format(rank.get("n_stocks", 0)), r["n_indep"],
               abs(r["worst"]) * 100, rank.get("generated", ""))))
    out.append(_card("這份回測的限制", (
        '<ul style="margin:0;padding-left:20px">'
        '<li>法人買超和融資沒有歷史資料，回測沒有包含這兩關。</li>'
        '<li>股票池是「現在還在市場上」的公司，下市的不在內，成績會偏樂觀。</li>'
        '<li>只涵蓋 2022 年底以後，大多是上漲行情，沒有經過完整的空頭。</li></ul>')))

    new, old = track.get("new") or {}, track.get("old") or {}
    if new.get("n"):
        t = ('%s 之後上榜、已滿 20 個交易日的有 %d 筆：平均 %s，同期 0050 %s，贏的比例 %.0f%%。'
             % (rec_tracker.RULE_SINCE, new["n"], _p(new["ret"]), _p(new["bench"]), new["win"] * 100))
        t += _table(["上榜日", "股票", "20 日後", "0050"],
                    [[x["date"], "%s %s" % (esc(x["code"]), esc(x["name"])), _p(x["ret20"]), _p(x["bench20"])]
                     for x in track.get("rows", [])])
    else:
        t = ('現在這套規則 %s 才上線，目前記錄了 %d 筆，還沒有任何一筆滿 20 個交易日。滿了會自動列在這裡，不管輸贏。'
             % (rec_tracker.RULE_SINCE, track.get("n_waiting", 0)))
    if old.get("n"):
        t += ('<div class="muted" style="margin-top:8px">之前的舊規則（%s ~ %s，%d 筆）：20 日平均 %s，'
              '同期 0050 %s，只有 %.0f%% 贏。這就是換掉它的原因。</div>'
              % (old["start"], old["end"], old["n"], _p(old["ret"]), _p(old["bench"]), old["win"] * 100))
    out.append(_card("上榜之後的真實表現", t))
    if recs:
        out.append(_card("今天的名單", _table(
            ["股票", "離一年高點", "近 20 日", "年化波動"],
            [['<a href="rec_stocks.html#s%s">%s %s</a>' % (esc(r["code"]), esc(r["code"]), esc(r["name"])),
              _p(r.get("dd")), _p(r.get("mom20")), "%.0f%%" % (r["vol"] * 100)] for r in recs])
            + '<div class="muted" style="margin-top:8px">點股票看個別報告。</div>'))
    return "".join(out)


# ---------------- 每檔報告 ----------------
def facts(r: Dict, hist: Optional[Dict], fund: Optional[Dict]) -> Dict:
    """報告要用的數字。均線用原始收盤價（和 K 線同一把尺），報酬與跌幅用還原權值。"""
    close = A.clean((hist or {}).get("close") or [])
    adj = A.clean((hist or {}).get("adjclose") or []) or close
    ma50 = A.sma(close, 50) if len(close) >= 50 else None
    ma200 = A.sma(close, 200) if len(close) >= 200 else None
    mdd, peak = 0.0, None
    for x in adj[-252:]:
        peak = x if peak is None else max(peak, x)
        mdd = min(mdd, x / peak - 1)
    return {"price": r["price"], "ma50": ma50, "ma200": ma200, "mdd": mdd if adj else None,
            "y1": adj[-1] / adj[-252] - 1 if len(adj) >= 252 else None,
            "m6": adj[-1] / adj[-121] - 1 if len(adj) >= 121 else None,
            "yoy": (fund or {}).get("yoy"), "cyoy": (fund or {}).get("cyoy"),
            "amt": (fund or {}).get("amt")}


def risks(r: Dict, f: Dict) -> List[str]:
    out = []
    if r["dd"] < -0.10:
        out.append("離一年高點還有 %.0f%%，並不在高點附近；它上榜是因為其他股票跌更多。" % abs(r["dd"] * 100))
    if r["vol"] >= 0.50:
        out.append("年化波動 %.0f%%，漲跌比大盤劇烈得多。" % (r["vol"] * 100))
    if f["mdd"] is not None and f["mdd"] <= -0.30:
        out.append("過去一年曾從高點跌掉 %.0f%%。" % abs(f["mdd"] * 100))
    if f["ma50"] and f["price"] < f["ma50"]:
        out.append("股價在 50 日均線（約 %.1f）之下，中期趨勢偏弱。" % f["ma50"])
    if f["ma200"] and f["price"] < f["ma200"]:
        out.append("股價在 200 日均線（約 %.1f）之下，長期趨勢偏弱。" % f["ma200"])
    if r["mom20"] >= 0.12:
        out.append("近 20 日已漲 %.0f%%，短線漲得急。" % (r["mom20"] * 100))
    if f["yoy"] is not None and f["yoy"] < 0:
        out.append("最近一個月營收比去年同月少 %.0f%%。" % abs(f["yoy"]))
    if f["amt"] is not None and f["amt"] < 1e8:
        out.append("一天成交約 {:,.0f} 萬元，金額偏小，大筆買賣容易影響價格。".format(f["amt"] / 1e4))
    if r.get("flagtxt"):
        out.append("近期有公告：%s" % r["flagtxt"])
    return out or ["目前沒有觸發我們檢查的風險條件，不代表沒有風險。"]


def theme_html(code: str, q: Optional[Dict], esc) -> str:
    """題材熱度與同題材／同產業比較；只描述，不影響名單排序。"""
    if not q or not (q["themes"] or q["industry"]):
        return "<div>這檔目前沒有足夠的同類股票可以比較。</div>"
    out = []
    for t in q["themes"]:
        out.append("<div><b>%s</b>近期<b>%s</b>：%d 檔平均近 4 週 %s，法人近 5 日合計 %s。%s</div>" % (
            esc(t["theme"]), t["state"], t["n"], _p(t["mom"]), _lot(t["net5"]),
            "這檔在同題材排第 %d。" % t["rank"] if t["rank"] else ""))
        out.append(_table(["同題材", "近 4 週"], [
            [("<b>%s %s</b>" if c == code else "%s %s") % (esc(c), esc(nm)), _p(v)] for c, nm, v in t["rows"]]))
    if not q["themes"]:
        out.append("<div>沒有對應到我們追蹤的具體題材，是因為產業分類符合才進入篩選。</div>")
    d = q["industry"]
    if d:
        out.append("<div>同產業（%s）%d 檔的中位數近 4 週 %s，這檔 %s，排第 %d。</div>" % (
            esc(d["name"]), d["n"], _p(d["mom"]), _p(d["own"]), d["rank"]))
    day = lambda s: "%d/%d" % (int(s[4:6]), int(s[6:]))                      # noqa: E731
    out.append('<div class="muted" style="font-size:12.5px">全市場中位數同期 %s。期間 %s～%s，用原始收盤價計算，沒有還原除權息。'
               '題材表由人工維護，跟著題材買有沒有用還在記錄驗證，所以不影響名單排序。</div>'
               % (_p(q["market"]), day(q["start"]), day(q["end"])))
    return "".join(out)


def stock_html(i: int, n: int, r: Dict, hist: Optional[Dict], fund: Optional[Dict], esc,
               peer: Optional[Dict] = None) -> str:
    f = facts(r, hist, fund)
    ok = lambda b: '<b style="color:#1a9bdf">符合</b>' if b else '<b style="color:#c98a1e">不符</b>'  # noqa: E731
    kl = r.get("kline")
    k = ('<div class="kwrap"><div class="kchart" data-k=\'%s\'></div></div>'
         % json.dumps(kl, separators=(",", ":")).replace("'", "&#39;")) if kl and kl.get("rows") else ""
    h = '<h3 style="font-size:14.5px;margin:14px 0 4px">%s</h3>'
    p = ['<div class="card" id="s%s" style="margin:14px 0;scroll-margin-top:90px;font-size:14px;line-height:1.75">'
         '<h2>%s <span class="muted">%s・收 %.2f・第 %d／%d 名</span></h2>%s'
         % (esc(r["code"]), esc(r["name"]), esc(r["code"]), r["price"], i, n, k)]
    p.append(h % "為什麼在名單上" + _table(["條件", "目前", "結果"], [
        ["離一年高點（排序依據）", _p(r["dd"]), "第 %d 名" % i],
        ["法人近 5 日買超", _lot(r.get("net5") or 0), ok((r.get("net5") or 0) > 0)],
        ["近 20 日漲跌 %+.0f~%+.0f%%" % (cfg.STOCK_TOP_MIN_MOM20 * 100, cfg.STOCK_TOP_MAX_MOM20 * 100),
         _p(r["mom20"]), ok(cfg.STOCK_TOP_MIN_MOM20 <= r["mom20"] <= cfg.STOCK_TOP_MAX_MOM20)],
        ["年化波動 ≤ %.0f%%" % (cfg.STOCK_TOP_MAX_VOL * 100), "%.0f%%" % (r["vol"] * 100),
         ok(r["vol"] <= cfg.STOCK_TOP_MAX_VOL)]]))
    st = []
    if f["m6"] is not None:
        st.append("近 6 個月 %s%s。" % (_p(f["m6"]), "，近一年 %s" % _p(f["y1"]) if f["y1"] is not None else ""))
    if f["ma50"] and f["ma200"]:
        st.append("股價在 50 日均線（%.1f）%s、200 日均線（%.1f）%s。" % (
            f["ma50"], "之上" if f["price"] >= f["ma50"] else "之下",
            f["ma200"], "之上" if f["price"] >= f["ma200"] else "之下"))
    if f["yoy"] is not None:
        st.append("最近月營收年增 %+.0f%%%s。" % (
            f["yoy"], "，今年累計 %+.0f%%" % f["cyoy"] if f["cyoy"] is not None else ""))
    tag = stock._tag_text(r.get("industry", ""), r.get("themes", []))
    if tag:
        st.append("分類：%s。" % esc(tag))
    p.append(h % "目前狀況" + "".join("<div>%s</div>" % x for x in st))
    p.append(h % "題材與同業比較" + theme_html(r["code"], peer, esc))
    p.append(h % "各項評分" + "".join(
        '<div style="display:flex;justify-content:space-between;gap:10px;border-top:1px solid #e2e9f2;padding:5px 0">'
        '<span>%s<br><span class="muted" style="font-size:12px">%s</span></span><b>%.0f</b></div>'
        % (esc(name), esc(d), s) for name, s, _w, d in r["components"])
        + '<div class="muted" style="font-size:12.5px">進場分數 %.1f，由上面幾項加權而成，不影響名單排序。</div>' % r["score"])
    p.append(h % "要留意的風險" + '<ul style="margin:0;padding-left:20px">%s</ul>'
             % "".join("<li>%s</li>" % esc(x) for x in risks(r, f)))
    gone = ["法人近 5 日由買超轉為賣超",
            "20 日漲跌超出 %+.0f%% 到 %+.0f%%" % (cfg.STOCK_TOP_MIN_MOM20 * 100, cfg.STOCK_TOP_MAX_MOM20 * 100),
            "有更多股票比它更接近一年高點"]
    p.append(h % "什麼情況會掉出名單" + '<ul style="margin:0;padding-left:20px">%s</ul>'
             % "".join("<li>%s</li>" % x for x in gone)
             + '<div class="muted" style="font-size:12.5px">名單每天重排，掉出去不等於該賣，上榜也不等於該買。</div></div>')
    return "".join(p)


def stocks_html(recs: List[Dict], fund: Dict, esc, peer: Optional[Dict] = None) -> str:
    jump = "".join('<a href="#s%s" style="display:inline-block;padding:6px 12px;margin:0 6px 6px 0;border-radius:999px;'
                   'background:rgba(36,120,200,.10);color:#1d5c9e;text-decoration:none;font-size:13px">%s</a>'
                   % (esc(r["code"]), esc(r["name"])) for r in recs)
    body = "".join(stock_html(i, len(recs), r, (stock._YH_CACHE.get(r["code"]) or (None,))[0],
                              fund.get(r["code"]), esc, (peer or {}).get(r["code"])) for i, r in enumerate(recs, 1))
    return ('<h1>名單個股報告</h1><div class="muted">%s・由資料自動產生・非投資建議・'
            '<a href="rec_backtest.html">名單怎麼選、過去準不準</a></div><div style="margin:12px 0 4px">%s</div>%s'
            % (esc(recs[0].get("generated_at", "")) if recs else "", jump, body))


def render(recs: List[Dict], shared: Optional[Dict] = None, universe: Optional[List[Dict]] = None) -> None:
    from dashboard import _esc, nav, with_pwa
    peer = {r["code"]: theme_log.peers(r["code"], shared, universe) for r in recs} if shared and universe else {}
    track = rec_tracker.track_summary(rec_tracker.load_history())
    pages = {"rec_backtest.html": ("名單怎麼選", logic_html(recs, stock.LAST_FUNNEL, _load(cfg.RANK_REPORT), track, _esc), ""),
             "rec_stocks.html": ("名單個股報告", stocks_html(recs, _fundamentals(), _esc, peer), stock._KLINE_JS)}
    for fn, (title, body, js) in pages.items():
        html = stock._page_html(title, nav("stocks", include_css=True), body, js).replace('class="wrap wide"', 'class="wrap"')
        with open(os.path.join(cfg.OUTPUT_DIR, fn), "w", encoding="utf-8") as f:
            f.write(with_pwa(html))
