# -*- coding: utf-8 -*-
r"""① 本地新聞監控（純 Python，接進每日排程）。

做的事：抓最新財經新聞標題（Google News RSS + 鉅亨網）→ 標出相關個股 →
用「價格反應」量化『是否已反映』（消息出來後該股近期有沒有已經大漲/大跌）。

明確界線：這支**只抓標題、不判斷真偽**。真偽與合理性判讀是『每日 AI 簡報』(②) 的工作，
因為那需要 LLM 逐條交叉查證，純 Python 做不來。本頁僅供快速掃描，非投資建議。
"""
from __future__ import annotations

import datetime as dt
import re
import urllib.parse
import xml.etree.ElementTree as ET
from typing import Dict, Optional

import requests

import analytics as A
import config as cfg
import sources as src

_S = requests.Session()
_S.headers.update({"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"})

GN = "https://news.google.com/rss/search?q=%s&hl=zh-TW&gl=TW&ceid=TW:zh-Hant"
QUERIES = ["台股 大盤", "台積電", "AI 半導體 台股", "美股 那斯達克 標普", "聯準會 Fed 利率 通膨"]
CNYES = "https://news.cnyes.com/rss/v1/news/category/tw_stock"


def _get(url, timeout=20):
    for _ in range(2):
        try:
            r = _S.get(url, timeout=timeout)
            if r.status_code == 200 and r.content:
                return r
        except Exception:
            pass
    return None


def _parse_rss(content, default_source=None):
    out = []
    try:
        root = ET.fromstring(content)
        for it in root.findall(".//item"):
            title = (it.findtext("title") or "").strip()
            link = (it.findtext("link") or "").strip()
            pub = (it.findtext("pubDate") or "").strip()
            src_name = default_source
            # Google News 把來源放在 title 結尾 " - 媒體"，或 <source>
            s_el = it.find("source")
            if s_el is not None and s_el.text:
                src_name = s_el.text.strip()
            elif " - " in title:
                parts = title.rsplit(" - ", 1)
                title, src_name = parts[0].strip(), parts[1].strip()
            if title:
                out.append({"title": title, "link": link, "source": src_name or "", "pub": pub})
    except Exception:
        pass
    return out


def fetch_headlines(per_query=8, total=28):
    items = []
    for q in QUERIES:
        r = _get(GN % urllib.parse.quote(q + " when:3d"))
        if r:
            items += _parse_rss(r.content)[:per_query]
    r = _get(CNYES)
    if r:
        items += _parse_rss(r.content, default_source="鉅亨網")[:10]
    # 去重（用標題前 18 字）
    seen, uniq = set(), []
    for it in items:
        key = it["title"][:18]
        if key in seen:
            continue
        seen.add(key)
        uniq.append(it)
    return uniq[:total]


def _name_map(shared):
    """建立 名稱→代碼 / 代碼集合，只取自選股＋題材股＋主要權值，避免亂標。"""
    stocks = (shared.get("valuation") or {}).get("stocks", {}) if shared else {}
    codes = set(cfg.STOCK_WATCHLIST)
    for lst in getattr(cfg, "THEMES", {}).values():
        codes.update(str(c) for c in lst)
    codes.update(["2330", "2317", "2454", "2308", "2382", "3231", "2412", "2881", "0050"])
    name2code = {}
    for c in codes:
        nm = (stocks.get(c) or {}).get("name")
        if nm and len(nm) >= 2:
            name2code[nm] = c
    return name2code, {c: (v or {}).get("name") or c for c, v in stocks.items()}


def _tag(title, name2code, valid_codes):
    tags = []
    for nm, c in name2code.items():
        if nm in title:
            tags.append((c, nm))
    for m in re.findall(r"(?<![\d,.])\d{4}[A-Z]?(?![\d,.%]|\s*[年點元])", title):   # 四碼且是真實代碼；年份、點數、價格不算
        if m in valid_codes and not any(c == m for c, _ in tags):
            tags.append((m, valid_codes[m]))
    # 去重
    out, seen = [], set()
    for c, nm in tags:
        if c not in seen:
            seen.add(c); out.append((c, nm))
    return out[:3]


def _reaction(code):
    h = next((x for x in (src.yahoo_history(s, rng="1mo") for s in src.yahoo_symbols(code)) if x), None)
    c = A.clean(h["close"]) if h else []
    if len(c) < 6:
        return None
    d1 = c[-1] / c[-2] - 1
    d5 = c[-1] / c[-6] - 1
    if d1 >= 0.035 or d5 >= 0.12:
        label, light = "近期已大漲，利多多已反映（追高留意）", "amber"
    elif d1 <= -0.035 or d5 <= -0.12:
        label, light = "近期已大跌，利空多已反映", "amber"
    else:
        label, light = "尚未明顯反映", "green"
    return {"d1": d1, "d5": d5, "label": label, "light": light}


def assess(shared=None, twii_close=None) -> Optional[Dict]:
    heads = fetch_headlines()
    if not heads:
        return None
    name2code, valid = _name_map(shared)
    # 標記個股
    uniq_codes = []
    for h in heads:
        h["tags"] = _tag(h["title"], name2code, valid)
        for c, _ in h["tags"]:
            if c not in uniq_codes:
                uniq_codes.append(c)
    # 價格反應（限 12 檔）
    react = {}
    for c in uniq_codes[:12]:
        r = _reaction(c)
        if r:
            react[c] = r
    for h in heads:
        h["react"] = [(c, nm, react.get(c)) for c, nm in h["tags"] if react.get(c)]
    # 大盤層級「是否已反映」用工具現有讀數
    twii = A.clean(twii_close) if twii_close else []
    market = None
    if len(twii) >= 200:
        ext = A.dist_from_ma(twii, 200)
        if ext is not None:
            market = ("大盤已處於距 200 日均 %+.0f%% 的延伸狀態，AI 多頭題材大致已反映；"
                      "利空（槓桿/集中）通常尚未反映。" % (ext * 100))
    return {"headlines": heads, "market": market,
            "generated_at": dt.datetime.now().strftime("%Y-%m-%d %H:%M")}


_CSS = """<style>
body{margin:0;background:#f5f8fb;color:#17293a;font-family:"Segoe UI","Microsoft JhengHei",system-ui,sans-serif;line-height:1.6}
.wrap{max-width:860px;margin:0 auto;padding:26px 20px 70px}
h1{font-size:24px;margin:0 0 2px}.muted{color:#5f7183;font-size:13px}a{color:#2478c8;text-decoration:none}
h2{font-size:15px;margin:26px 0 12px;padding-left:10px;border-left:3px solid #2478c8}
.box{background:#ffffff;border:1px solid #dbe4ee;border-radius:12px;padding:12px 16px;margin-bottom:10px}
.nl{padding:4px 18px}.nr{padding:12px 0;border-top:1px solid #e8eef4}.nr:first-child{border-top:0}
.nr a{display:block;color:#17293a;font-size:15px;line-height:1.55}.src{color:#5f7183;font-size:12.5px;margin-right:8px}
.chip{display:inline-block;font-size:12.5px;padding:1px 8px;border-radius:7px;margin:4px 6px 0 0;background:#eef3f8;color:#17293a;white-space:nowrap}
.up{color:#c23030}.dn{color:#1a7f4b}summary{min-height:48px;line-height:48px;color:#1f6bb0;font-weight:700;font-size:14px;cursor:pointer}
.brief{background:#141b27;border:1px solid #dbe4ee;border-radius:12px;padding:14px 18px;white-space:pre-wrap;font-size:14px}
</style>"""


def _esc(s):
    return (str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))


def render_news_page(data: Dict, briefing_html: str = None) -> str:
    import os
    from dashboard import nav, with_pwa
    parts = ['<!DOCTYPE html><html lang="zh-Hant"><head><meta charset="utf-8">',
             '<meta name="viewport" content="width=device-width,initial-scale=1,maximum-scale=1,user-scalable=no,viewport-fit=cover">',
             '<meta http-equiv="refresh" content="%d">' % getattr(cfg, "REFRESH_SECONDS", 1800),
             '<title>市場消息</title>', _CSS, '</head><body>', nav("news", include_css=True),
             '<div class="wrap">', '<h1>消息</h1>',
             '<div class="muted">%s 更新・非投資建議</div>' % _esc(data.get("generated_at", ""))]

    if briefing_html:
        parts.append('<h2>每日 AI 簡報（已多源查證真偽・非投資建議）</h2>')
        parts.append('<div class="brief">%s</div>' % briefing_html)

    na = load_news_adjust() or {}
    if na.get("reason"):
        parts.append('<div class="box" style="border-left:3px solid var(--accent)">'
                     '🧾 <b>今日歸納</b>：%s'
                     '<span class="muted" style="margin-left:6px;font-size:12px">'
                     '（%s・已反映進大盤分數 %+.1f）</span></div>'
                     % (_esc(na.get("reason") or ""), _esc(na.get("asof") or ""),
                        float(na.get("delta") or 0)))
    pod = data.get("podcast")
    if pod:
        parts.append('<a href="%s" target="_blank" rel="noopener" class="box" '
                     'style="display:block;text-decoration:none">🎙️ 最新一集：%s'
                     '<span class="muted" style="margin-left:8px;font-size:12px">%s・點了去聽，'
                     '這裡不劇透</span></a>'
                     % (_esc(pod.get("link") or "#"), _esc(pod.get("title") or ""),
                        _esc(pod.get("date") or "")))
    def row(h):
        t, s = h["title"].strip(), h["source"].strip()
        if s and t.endswith(s):                          # Google News 的標題尾巴會再寫一次來源
            t = t[:-len(s)].rstrip(" -－|｜")
        chips = "".join('<span class="chip">%s <b class="%s">%+.1f%%</b></span>'
                        % (_esc(nm or c), "up" if r["d5"] >= 0 else "dn", r["d5"] * 100) for c, nm, r in h.get("react", []))
        return ('<div class="nr"><a href="%s" target="_blank" rel="noopener">%s</a><span class="src">%s</span>%s</div>'
                % (_esc(h.get("link") or "#"), _esc(t), _esc(s), chips))
    heads = data["headlines"]
    parts.append('<h2>新聞標題</h2><div class="muted" style="margin:-6px 0 10px">機器自動抓的，沒有查證真假。標籤是那檔股票近 5 日漲跌。</div>')
    parts.append('<div class="box nl">%s%s</div>' % (
        "".join(row(h) for h in heads[:10]),
        '<details><summary>再看 %d 則</summary>%s</details>' % (len(heads) - 10, "".join(row(h) for h in heads[10:])) if len(heads) > 10 else ""))
    parts.append('<div class="muted" style="margin-top:16px">來源：Google News、鉅亨網。</div>')
    parts.append('</div></body></html>')
    html = with_pwa("".join(parts))
    os.makedirs(cfg.OUTPUT_DIR, exist_ok=True)
    with open(os.path.join(cfg.OUTPUT_DIR, "news.html"), "w", encoding="utf-8") as f:
        f.write(html)
    return html


def set_news_adjust(delta, reason, confidence="中"):
    """由『已查證的簡報』寫入消息面微調（只反映尚未反映的催化/真偽變化）。"""
    import json, os
    os.makedirs(cfg.DATA_DIR, exist_ok=True)
    obj = {"delta": float(delta), "reason": reason, "confidence": confidence,
           "asof": dt.date.today().strftime("%Y-%m-%d")}
    with open(cfg.NEWS_ADJUST_FILE, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False)
    return obj


def load_news_adjust():
    import json, os
    if not os.path.exists(cfg.NEWS_ADJUST_FILE):
        return None
    try:
        with open(cfg.NEWS_ADJUST_FILE, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def effective_news_adjust():
    """回傳 (delta_effective, info)：已套用上限與『時間線性衰退』。簡報沒更新就自動淡出。"""
    if not getattr(cfg, "NEWS_ADJUST_ENABLED", False):
        return 0.0, None
    na = load_news_adjust()
    if not na:
        return 0.0, None
    try:
        asof = dt.datetime.strptime(na["asof"], "%Y-%m-%d").date()
    except Exception:
        return 0.0, na
    age = (dt.date.today() - asof).days
    maxage = getattr(cfg, "NEWS_ADJUST_MAX_AGE_DAYS", 5)
    if age < 0 or age > maxage:
        return 0.0, na
    decay = max(0.0, 1 - age / maxage) if maxage else 1.0
    cap = getattr(cfg, "NEWS_ADJUST_CAP", 8)
    delta = max(-cap, min(cap, na.get("delta", 0))) * decay
    return round(delta, 1), na


def _load_briefing():
    """若 ②（每日 AI 簡報）有寫入 data/briefing.txt 就讀進來顯示。

    簡報是純文字、本身沒有有效期；若 ② 沒跑，舊簡報會一直被當成「今天的」顯示。
    所以這裡用檔案的最後修改時間把關：超過 BRIEFING_MAX_AGE_DAYS（預設 5 天）
    就視為過期、自動不顯示，避免三週前的分析被誤當成最新。
    """
    import os, time
    p = os.path.join(cfg.DATA_DIR, "briefing.txt")
    if not os.path.exists(p):
        return None
    maxage = getattr(cfg, "BRIEFING_MAX_AGE_DAYS", 5)
    try:
        age_days = (time.time() - os.path.getmtime(p)) / 86400.0
        if maxage and age_days > maxage:
            print("  · 簡報 briefing.txt 已 %.1f 天沒更新（>%d 天）→ 自動不顯示"
                  % (age_days, maxage))
            return None
        with open(p, encoding="utf-8") as f:
            return _esc(f.read().strip())
    except Exception:
        return None

