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
import list_live
import list_rule
import rec_tracker
import sources as src
import stock
import theme_log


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
def logic_html(recs: List[Dict], exam: Optional[Dict], track: Dict, log: List[Dict], esc) -> str:
    out = ['<h1>名單怎麼選、過去準不準</h1><div class="muted">強勢股觀察名單的完整說明・非投資建議</div>']
    if exam:
        c, m, a, ok = exam["cagr"], exam["mdd"], exam["avg6m"], exam["pass"]
        out.append(_card("先講結論", (
            '用 2010～2022 年考過一次，名單每年約賺 <b>%.1f%%</b>，0050 是 <b>%.1f%%</b>。但事先訂的三條標準只過了 %d 條，<b>%s</b>。'
            '賺得多有一大部分靠 2021 年，差距也還沒大到可以排除運氣，所以<b>核心部位放 0050 就夠了</b>。')
            % (c["list"] * 100, c["b0050"] * 100, sum(ok), "算及格" if all(ok) else "不及格")))
    out.append(_card("怎麼選出來的", (
        '<ol style="margin:0;padding-left:20px"><li>上市公司裡，近四季有獲利的。</li>'
        '<li>平均成交金額前 %d 大。</li><li>按「<b>離一年最高價多近</b>」排序，取前 %d 檔，同產業最多 %d 檔。</li>'
        '<li>每季第一個交易日換一次。原有的股票還在前 %d 名就留著。</li></ol>'
        '<div class="muted" style="margin-top:8px">規則在 2026-12-22 鎖住，到 2027-06-30 之前不改，只修資料和程式錯誤。</div>')
        % (list_rule.POOL_N, list_rule.PICK_N, list_rule.IND_CAP, list_rule.KEEP_RANK)))
    if exam:
        mark = lambda b: "<b>%s</b>" % ("過" if b else "沒過")                 # noqa: E731
        out.append(_card("考試成績", _table(["標準（考前訂好）", "名單", "對手", "結果"], [
            ["約 6 個月平均贏 0050", _p(a["list"]), _p(a["b0050"]), mark(ok[0])],
            ["也贏整池 100 檔平均買", _p(a["list"]), _p(a["pool"]), mark(ok[1])],
            ["最大跌幅比 0050 小", _p(m["list"]), _p(m["b0050"]), mark(ok[2])]]) + (
            '<div class="muted" style="margin-top:8px">%s ~ %s，共 %d 季，名單有扣手續費和稅，0050 沒扣。約 6 個月的期間裡，名單有 %.0f%% 贏 0050。</div>'
            % (exam["start"], exam["end"], exam["quarters"], exam["win6m"] * 100))))
        if exam.get("years"):
            out.append(_card("每一年", _table(["年", "名單", "0050"], [[y, "%+d%%" % v[0], "%+d%%" % v[1]] for y, v in exam["years"].items()])
                             + '<div class="muted" style="margin-top:8px">%d 年裡贏 %d 年。這張表是考完才加的分析，不影響及格與否。</div>'
                             % (len(exam["years"]), sum(v[0] > v[1] for v in exam["years"].values()))))
    out.append(_card("這次考試的限制", (
        '<ul style="margin:0;padding-left:20px"><li>選「離高點多近」之前，我們用 2023 年以後的資料比較過好幾種方法。2010～2022 年沒有參與挑選，但這個方法本來就很有名。</li>'
        '<li>已下市的公司有補進來。下市後用最後一個價格計算，所以倒閉公司的損失可能低估。</li>'
        '<li>產業用現在的分類，不是當年的。</li>'
        '<li>統計上還不夠強：每季平均多賺的部分，t 值約 1.2，一般要 2 以上才比較不像運氣。</li></ul>')))
    done = [x for x in log if x.get("counted")]
    t = "正式紀錄從 2027 年 1 月第一個交易日開始，之後每季的名單都會列在這裡，不管輸贏。" if not done else _table(
        ["季", "選股日", "名單"], [[x["quarter"], x["signal"], "、".join(esc(c) for c, _ in x["picks"])] for x in done])
    for k, name in (("new", "上一版（2026-11-30 起，每天選 8 檔）"), ("old", "更早的版本")):
        o = track.get(k) or {}
        if o.get("n"):
            t += ('<div class="muted" style="margin-top:8px">%s：%d 筆，20 個交易日平均 %s，同期 0050 %s，%.0f%% 贏。</div>'
                  % (name, o["n"], _p(o["ret"]), _p(o["bench"]), o["win"] * 100))
        elif k == "new" and track.get("n_waiting"):
            t += '<div class="muted" style="margin-top:8px">%s：%d 筆，還沒滿 20 個交易日，滿了照樣公布。</div>' % (name, track["n_waiting"])
    out.append(_card("上榜之後的真實表現", t))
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
        out.append("離一年高點還有 %.0f%%，並不在高點附近；選股之後股價已經變動。" % abs(r["dd"] * 100))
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
    kl = r.get("kline")
    k = ('<div class="kwrap"><div class="kchart" data-k=\'%s\'></div></div>'
         % json.dumps(kl, separators=(",", ":")).replace("'", "&#39;")) if kl and kl.get("rows") else ""
    h = '<h3 style="font-size:14.5px;margin:14px 0 4px">%s</h3>'
    p = ['<div class="card" id="s%s" style="margin:14px 0;scroll-margin-top:90px;font-size:14px;line-height:1.75">'
         '<h2>%s <span class="muted">%s・收 %.2f・第 %d／%d 檔</span></h2>%s'
         % (esc(r["code"]), esc(r["name"]), esc(r["code"]), r["price"], i, n, k)]
    p.append(h % "為什麼在名單上" + _table(["條件", "目前", "結果"], [
        ["選股當天離一年高點（排序依據）", _p(r["near"]), "第 %d 檔" % i],
        ["現在離一年高點", _p(r["dd"]), ""], ["年化波動（只供參考）", "%.0f%%" % (r["vol"] * 100), ""]]))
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
        % (esc(name), esc(d), s) for name, s, _w, d in r["components"] if not name.startswith("大盤"))
        + '<div class="muted" style="font-size:12.5px">每項 0～100，只描述現況，不影響名單，也沒有驗證過能預測漲跌。</div>')
    p.append(h % "要留意的風險" + '<ul style="margin:0;padding-left:20px">%s</ul>'
             % "".join("<li>%s</li>" % esc(x) for x in risks(r, f)))
    p.append('<div class="muted" style="font-size:12.5px;margin-top:12px">下次換股時，掉出前 %d 名、虧損或成交變冷就會離開名單。'
             '離開不等於該賣，上榜也不等於該買。</div></div>' % list_rule.KEEP_RANK)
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
    pages = {"rec_backtest.html": ("名單怎麼選", logic_html(recs, _load(os.path.join(cfg.BASE_DIR, "docs", "list_exam_2010_2022.json")), track, list_live.load(), _esc), ""),
             "rec_stocks.html": ("名單個股報告", stocks_html(recs, _fundamentals(), _esc, peer), stock._KLINE_JS)}
    for fn, (title, body, js) in pages.items():
        html = stock._page_html(title, nav("stocks", include_css=True), body, js).replace('class="wrap wide"', 'class="wrap"')
        with open(os.path.join(cfg.OUTPUT_DIR, fn), "w", encoding="utf-8") as f:
            f.write(with_pwa(html))
