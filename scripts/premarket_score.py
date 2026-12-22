#!/usr/bin/env python3
"""盤前方向：用美股隔夜（台積電 ADR / 費半 / 標普）估今天台股開盤偏多或偏空。

2026-12 以前算的是「盤前預估分數」。回頭比對，它猜隔天分數比「直接沿用前一天」還不準
（平均差 8.3 比 7.4 分），但猜開盤漲跌方向很準，所以改成只講方向。
依據：2021-12～2026-12 共 1168 個交易日，隔夜加權漲跌達 0.5% 的 915 天裡，
開盤方向 84% 相同（前後兩半都是 84%）、收盤方向 74% 相同；開盤本來就有 58% 是上漲。
外資台指期未平倉長期滿格偏空，等於固定扣分，沒有方向資訊，已拿掉。

用法:
    python scripts/premarket_score.py            # 抓行情、寫回 index.html
    python scripts/premarket_score.py --dry-run  # 只印出，不改檔
    python scripts/premarket_score.py --self-test # 不連網，用假資料測算法/注入
    python scripts/premarket_score.py --window   # 只在台北週一至週五開盤前才算（排程用）

行情來源：先試 Yahoo，失敗改用 Stooq。全部抓不到時不動 index.html。
"""
import csv
import io
import json
import os
import re
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INDEX = os.path.join(ROOT, "index.html")

# 領先指標（台指夜盤 Yahoo/Stooq 抓不到，採 PREMARKET_SCORE.md 的 fallback 配置）
# 每個指標給 Yahoo 與 Stooq 兩種代號；SEMI 用 SOXX ETF 當費半的可靠代理。
INSTRUMENTS = {
    "ADR":  {"weight": 0.60, "name": "ADR",  "yahoo": "TSM",   "stooq": "tsm.us"},
    "SEMI": {"weight": 0.25, "name": "費半", "yahoo": "^SOX",  "stooq": "soxx.us"},
    "SPX":  {"weight": 0.15, "name": "標普", "yahoo": "^GSPC", "stooq": "^spx"},
}
FLAT = 0.5       # 隔夜加權漲跌（%）小於這個就說「方向不明」

PREMARKET_RE = re.compile(r'<div id="premarket".*?</div>', re.S)
# 主分數區塊：<h2>進場分數 NN</h2><p>……</p>
VERDICT_RE = re.compile(r'(<h2>進場分數\s*\d+(?:\.\d+)?</h2><p>.*?</p>)', re.S)


def _get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return r.read().decode()


def _pct(prev, last):
    if prev in (None, 0) or last is None:
        raise ValueError("收盤資料不足")
    return (last - prev) / prev * 100.0


def fetch_yahoo(sym):
    url = ("https://query1.finance.yahoo.com/v8/finance/chart/"
           + urllib.parse.quote(sym) + "?range=5d&interval=1d")
    closes = json.loads(_get(url))["chart"]["result"][0]["indicators"]["quote"][0]["close"]
    closes = [c for c in closes if c is not None]
    return _pct(closes[-2], closes[-1])


def fetch_stooq(sym):
    url = "https://stooq.com/q/d/l/?s=" + urllib.parse.quote(sym) + "&i=d"
    rows = list(csv.DictReader(io.StringIO(_get(url))))
    closes = [float(r["Close"]) for r in rows if r.get("Close") not in (None, "", "N/D")]
    return _pct(closes[-2], closes[-1])


def fetch_change_pct(inst):
    """先 Yahoo 後 Stooq，回傳最近一個交易日收盤漲跌 %。"""
    errs = []
    for src, sym in (("yahoo", inst["yahoo"]), ("stooq", inst["stooq"])):
        try:
            return (fetch_yahoo if src == "yahoo" else fetch_stooq)(sym)
        except Exception as e:
            errs.append(f"{src}:{e}")
    raise RuntimeError("；".join(errs))


def compute(changes):
    """changes: {canon_key: pct}。回傳 (隔夜加權漲跌 %, 依據字串)；缺的指標權重按比例補上。"""
    have = [k for k in INSTRUMENTS if k in changes]
    wsum = sum(INSTRUMENTS[k]["weight"] for k in have)
    ovn = sum(INSTRUMENTS[k]["weight"] * changes[k] for k in have) / wsum
    return round(ovn, 2), " / ".join(f"{INSTRUMENTS[k]['name']} {changes[k]:+.1f}%" for k in have)


def direction(ovn):
    return "方向不明" if abs(ovn) < FLAT else "偏多" if ovn > 0 else "偏空"


def badge_html(ovn, basis):
    d = direction(ovn)
    note = ("隔夜變動太小，看不出方向。" if d == "方向不明" else
            "過去 5 年同樣情況下，開盤方向約 84% 相同，收盤約 74%。只看方向，不是買賣訊號。")
    return (
        '<div id="premarket" style="margin:8px 0 2px;padding:7px 11px;'
        'border-radius:10px;background:rgba(47,124,196,.08);'
        'border:1px solid #d8e2ec;font-size:12.5px;'
        'line-height:1.5;color:#3f5468">'
        f'📡 今天開盤預估 <b>{d}</b>（隔夜 {basis}）<br>'
        f'<span style="color:#5f7183">{note}</span></div>'
    )


def inject(html, badge):
    """移除舊的盤前徽章（冪等），把新的接在主分數段落後。"""
    html = PREMARKET_RE.sub('', html)
    if not VERDICT_RE.search(html):
        raise SystemExit("index.html 找不到主分數區塊，無法注入盤前徽章")
    return VERDICT_RE.sub(lambda m: m.group(1) + badge, html, count=1)


# 「盤前」只在開盤前有意義。GitHub 排程常延遲好幾小時（實測 08:30 的排程拖到
# 12:52～15:01 才跑），沒有這道門，盤中甚至收盤後還會冒出一個「盤前預估」。
OPEN_HHMM = 900                   # 台股 09:00 開盤
TPE = timezone(timedelta(hours=8))


def in_premarket_window(now=None):
    now = now or datetime.now(TPE)
    return now.weekday() < 5 and now.hour * 100 + now.minute < OPEN_HHMM


def main():
    dry = "--dry-run" in sys.argv
    if "--window" in sys.argv and not in_premarket_window():
        print(f"現在台北 {datetime.now(TPE):%a %H:%M}，不在開盤前，不算盤前分數。")
        return
    if "--self-test" in sys.argv:
        html = open(INDEX, encoding="utf-8").read()
        ovn, basis = compute({"ADR": -2.24, "SEMI": -2.0, "SPX": -0.6})  # 假資料：昨晚美股收黑
        assert direction(ovn) == "偏空"
        out = inject(html, badge_html(ovn, basis))
        assert out.count('id="premarket"') == 1, "注入應只有一個徽章"
        assert inject(out, badge_html(ovn, basis)) == out, "重跑不應重複注入"
        print(f"[self-test] 隔夜 {ovn:+}% → {direction(ovn)}｜{basis}；注入冪等 OK")
        return

    html = open(INDEX, encoding="utf-8").read()
    changes = {}
    for key, inst in INSTRUMENTS.items():
        try:
            changes[key] = fetch_change_pct(inst)
        except Exception as e:
            print(f"⚠️ 抓 {inst['name']} 失敗：{e}", file=sys.stderr)
    if not changes:
        print("⚠️ 沒抓到任何隔夜行情，保持原樣不動 index.html。", file=sys.stderr)
        return
    ovn, basis = compute(changes)
    print(f"隔夜加權 {ovn:+}% → 開盤預估{direction(ovn)}｜{basis}")
    if dry:
        print(badge_html(ovn, basis))
        print("\n[dry-run] 沒有改檔。")
        return
    with open(INDEX, "w", encoding="utf-8") as f:
        f.write(inject(html, badge_html(ovn, basis)))
    print("已寫入 index.html ✓")


if __name__ == "__main__":
    main()
