"""「這些說法有用嗎」頁：把 data/claims.json 的數字寫成人話。結論跟著數字走，不寫死。"""
import datetime as dt
import json
import os
from typing import Dict, List, Optional

import config as cfg

COLOR = {"成立": "#1a7f4b", "不穩定": "#8a5f14", "分不清是不是運氣": "#8a5f14", "不成立": "#b3382c"}
LIST_REPORT = os.path.join(cfg.BASE_DIR, "docs", "list_exam_2010_2022.json")


def _p(v, d=1):
    return "%.*f%%" % (d, v * 100)


def _load(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def _ma(q, r, how):
    dd = "最大跌幅 %s，一直抱著是 %s" % (_p(-r["mdd"], 0), _p(-r["base_mdd"], 0))
    if -r["mdd"] > -r["base_mdd"]:
        dd += "，連少跌都沒做到"
    elif r["list"] < r["base"]:
        dd += "，有少跌一些，代價是少賺很多" if r["base"] - r["list"] > .03 else "，有少跌一些"
    return {"q": q, "v": r["verdict"],
            "a": "照做每年 %s，一直抱著 0050 每年 %s。" % (_p(r["list"]), _p(r["base"])),
            "more": "%s。這段期間要進出 %d 次。" % (dd, r["trades"]),
            "how": how + "訊號出現後隔一個交易日收盤才買賣，扣手續費和稅，空手時不算利息。", "period": r["period"]}


def build(c: Optional[Dict], adv: Optional[Dict], exam: Optional[Dict]) -> List[Dict]:
    """[{id,q,v,a,more,how,period}]；缺哪份資料就少哪一題。"""
    out = []
    c = c or {}
    if "ma20" in c:
        out.append({"id": "ma20", **_ma("跌破月線就該賣？", c["ma20"], "0050 收盤低於 20 日均線就賣，站回去再買。")})
    if "us" in c:
        r = c["us"]
        out.append({"id": "us", "q": "美股大漲，台股隔天就會漲？", "v": r["verdict"],
                    "a": "美股漲夠多的 %d 天裡，台股 %s 收漲；平常是 %s。" % (r["n"], _p(r["close"], 0), _p(r["base_close"], 0)),
                    "more": "但 %s 一開盤就已經漲上去了，等你能買到時，多半已經反映在價格裡。" % _p(r["open"], 0),
                    "how": "台積電 ADR 60%、費半 25%、標普 15% 加權，前一晚合計漲 0.5% 以上才算，看加權指數隔天的開盤和收盤。",
                    "period": r["period"]})
    if "foreign" in c:
        r = c["foreign"]
        out.append({"id": "foreign", "q": "外資買超，之後就會漲？", "v": r["verdict"],
                    "a": "外資買超的隔月，0050 平均 %+.1f%%；賣超的隔月平均 %+.1f%%。" % (r["buy"] * 100, r["sell"] * 100),
                    "more": "買超隔月有 %s 上漲，賣超隔月有 %s 上漲。買超 %d 個月、賣超 %d 個月。"
                            % (_p(r["buy_up"], 0), _p(r["sell_up"], 0), r["n_buy"], r["n_sell"]),
                    "how": "用證交所每月外資買賣超金額，看下一個月 0050 含息報酬。只看上市市場整體，不是個股。",
                    "period": r["period"]})
    if "cross" in c:
        out.append({"id": "cross", **_ma("均線黃金交叉就買、死亡交叉就賣？", c["cross"],
                                         "0050 的 5 日均線高於 20 日均線就持有，低於就賣。")})
    if "season" in c:
        r = c["season"]
        m = r["by_month"]
        lo, hi = m.index(min(m)) + 1, m.index(max(m)) + 1
        out.append({"id": "season", "q": "五窮六絕，5、6 月該避開？", "v": r["verdict"],
                    "a": "5、6 月平均 %+.1f%%，其他月份平均 %+.1f%%。" % (r["weak"] * 100, r["rest"] * 100),
                    "more": "平均最差的是 %d 月（%+.1f%%），最好的是 %d 月（%+.1f%%）。但月份只有 12 個，總會有一個最差，別拿來當規則。"
                            % (lo, m[lo - 1] * 100, hi, m[hi - 1] * 100),
                    "how": "加權指數每月漲跌，不含配息。", "period": r["period"]})
    try:
        r = adv["rules"]["deep_dd"]["assets"]["0050.TW"]
        n, gap = r["n_trigger"], r["irr_rule"] - r["irr_dca"]
        out.append({"id": "dip", "q": "跌深了就加碼，會賺更多？", "v": "分不清是不是運氣" if gap > 0 else "不成立",
                    "a": "大盤離高點跌超過 20% 就多投一倍，每年 {}；每月固定投，每年 {}。".format(_p(r["irr_rule"]), _p(r["irr_dca"])),
                    "more": "只觸發過 %d 個月，次數太少，看不出是真的有用還是剛好。差距也很小，不值得為了等大跌先把錢留著。" % n,
                    "how": "每月第一個交易日判斷一次，多投的是額外的錢，用年化報酬比較。", "period": adv.get("period", "")})
    except (KeyError, TypeError):
        pass
    if exam:
        a, p = exam["avg6m"], exam["pass"]
        out.append({"id": "list", "q": "我們自己的強勢股名單，贏得了 0050 嗎？", "v": "成立" if all(p) else "不成立",
                    "a": "持有約 6 個月，名單平均賺 %s，0050 平均賺 %s。" % (_p(a["list"]), _p(a["b0050"])),
                    "more": "事先訂好三條標準，過了 %d 條。最大跌幅 %s，0050 是 %s。"
                            % (sum(p), _p(-exam["mdd"]["list"], 0), _p(-exam["mdd"]["b0050"], 0)),
                    "how": "規則先寫死再考，只考一次，考完不改。每季換股，扣手續費和稅。", "period": "%s ~ %s" % (exam["start"], exam["end"])})
    return out


def load() -> List[Dict]:
    return build(_load(os.path.join(cfg.DATA_DIR, "claims.json")), _load(cfg.ADVICE_BACKTEST), _load(LIST_REPORT))


def featured(items: List[Dict], today=None) -> Optional[Dict]:
    """每週輪一題放首頁。"""
    if not items:
        return None
    return items[(today or dt.date.today()).isocalendar()[1] % len(items)]


def badge(v: str) -> str:
    return ('<span style="display:inline-block;font-size:12.5px;font-weight:700;color:#fff;background:%s;'
            'border-radius:8px;padding:2px 9px">%s</span>' % (COLOR.get(v, "#5b6d80"), v))


def inline(items: List[Dict], first: Optional[Dict] = None) -> str:
    """首頁用：一張卡列出全部題目，原地展開；本週那題排第一並先打開。"""
    from dashboard import _esc
    fid = first["id"] if first else None
    return '<div class="card fold" id="claims" style="display:block">%s</div>' % "".join(
        '<details%s><summary>%s%s</summary><p>%s</p></details>'
        % (" open" if x["id"] == fid else "", _esc(x["q"]), badge(x["v"]), _esc(x["a"]))
        for x in sorted(items, key=lambda x: x["id"] != fid))


def page(items: List[Dict]) -> str:
    import stock
    from dashboard import _esc, nav, with_pwa
    cards = "".join(
        '<div class="card" id="%s" style="display:block;padding:16px 18px;margin-top:12px;scroll-margin-top:80px">'
        '<h2 style="font-size:17px;margin:0 0 8px">%s</h2>%s'
        '<p style="margin:10px 0 0;font-size:15px;line-height:1.7"><b>%s</b> %s</p>'
        '<details style="margin-top:10px;font-size:13px;line-height:1.7"><summary style="cursor:pointer;padding:6px 0">怎麼測的</summary>'
        '<div class="muted">%s<br>期間：%s</div></details></div>'
        % (x["id"], _esc(x["q"]), badge(x["v"]), _esc(x["a"]), _esc(x["more"]), _esc(x["how"]), _esc(x["period"])) for x in items)
    body = ('<h1>這些說法有用嗎</h1><div class="muted">股市常聽到的話，用台股過去的資料驗一次。輸了也照寫。</div>%s'
            '<div class="card" style="display:block;padding:14px 18px;margin-top:12px;font-size:13px;line-height:1.8">'
            '<b>判定標準（看結果之前就寫好）</b><br>'
            '%s 全期和前後兩半都有效，而且差距大到不像運氣。<br>%s 全期有效，但其中一半沒效。<br>'
            '%s 方向一致，但差距或次數不夠。<br>%s 其餘情況。'
            '<div class="muted" style="margin-top:6px">過去有效不代表以後有效。非投資建議。</div></div>'
            % (cards, badge("成立"), badge("不穩定"), badge("分不清是不是運氣"), badge("不成立")))
    return with_pwa(stock._page_html("這些說法有用嗎", nav("index", include_css=True), body, "").replace('class="wrap wide"', 'class="wrap"'))


def render() -> List[Dict]:
    items = load()
    with open(os.path.join(cfg.OUTPUT_DIR, "claims.html"), "w", encoding="utf-8") as f:
        f.write(page(items))
    return items
