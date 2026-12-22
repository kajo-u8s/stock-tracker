# -*- coding: utf-8 -*-
r"""個股版進場分數（台股）。輸入代碼，套用同一套邏輯算出該檔的進場分數。

組成（權重在 config.STOCK_WEIGHTS）：
  • 大盤環境：用儀表板最近一次算出的綜合分數（同個大背景，人人一樣）。
  • 個股趨勢：距 200 日均、RSI、距 52 週高點回檔。
  • 個股籌碼：法人（外資＋投信）近 5 日買超 vs 散戶融資變化（個股版『法人 vs 散戶』）。
  • 個股估值：優先用「跟自身歷史比」的相對估值（每天累積），不足時退用「相對大盤中位數」。

兩種用法：
  py -X utf8 stock.py 2330        # 單一個股，印報告並產生 output/stock-2330.html
  （main.py 會自動把 config.STOCK_WATCHLIST 全部算好＋全市場輕量分，做成 output/stocks.html 個股分頁）

每檔另附『離場訊號』（續抱/警戒/轉弱明顯＋50 日均線參考線；回測只有微弱關聯，不是賣出訊號）：進場看便宜、離場看趨勢轉弱，兩者互補。
"""
from __future__ import annotations

import csv
import datetime as dt
import io
import bisect
import json
import os
import sys
import time

import analytics as A
import config as cfg
import sources as src
import scoring


def _band(score):
    return "green" if score >= cfg.LIGHT_GREEN_MIN else "red" if score < cfg.LIGHT_RED_MAX else "amber"


def _env_score():
    try:
        return json.load(open(cfg.RAW_CACHE, encoding="utf-8")).get("composite")
    except Exception:
        return None


# ------------------------- 個股估值歷史（算相對估值） -------------------------
def _record_val(code, val, date_str):
    if not val or val.get("pb") is None:
        return
    os.makedirs(cfg.DATA_DIR, exist_ok=True)
    seen = set()
    rows = []
    if os.path.exists(cfg.HISTORY_STOCK_VAL):
        with open(cfg.HISTORY_STOCK_VAL, encoding="utf-8", newline="") as f:
            for r in csv.reader(f):
                if len(r) >= 2:
                    rows.append(r)
                    seen.add((r[0], r[1]))
    if (date_str, str(code)) in seen:
        return
    rows.append([date_str, str(code),
                 "" if val.get("pb") is None else val["pb"],
                 "" if val.get("pe") is None else val["pe"],
                 "" if val.get("yield") is None else val["yield"]])
    with open(cfg.HISTORY_STOCK_VAL, "w", encoding="utf-8", newline="") as f:
        csv.writer(f).writerows(rows)


_VALH_CACHE = None


def _load_valh():
    global _VALH_CACHE
    if _VALH_CACHE is not None:
        return _VALH_CACHE
    cache = {}
    if os.path.exists(cfg.HISTORY_STOCK_VAL):
        with open(cfg.HISTORY_STOCK_VAL, encoding="utf-8", newline="") as f:
            for r in csv.reader(f):
                if len(r) < 5:
                    continue
                pbs, ylds = cache.setdefault(r[1], ([], []))
                try:
                    if r[2]:
                        pbs.append(float(r[2]))
                except ValueError:
                    pass
                try:
                    if r[4]:
                        ylds.append(float(r[4]))
                except ValueError:
                    pass
    _VALH_CACHE = cache
    return cache


# ------------- 全市場收盤價滾動快照（給搜尋股輕量技術分；每日累積） -------------
_PRICEHIST = os.path.join(cfg.DATA_DIR, "price_hist_all.csv")


def _record_prices(dayohlc, date_str, keep_days=90):
    """把今日全市場收盤追加到 price_hist_all.csv（date,code,close），同日去重、只留最近 keep_days 個交易日。"""
    if not dayohlc:
        return
    os.makedirs(cfg.DATA_DIR, exist_ok=True)
    seen, rows = set(), []
    if os.path.exists(_PRICEHIST):
        with open(_PRICEHIST, encoding="utf-8", newline="") as f:
            for r in csv.reader(f):
                if len(r) >= 3:
                    rows.append(r); seen.add((r[0], r[1]))
    added = 0
    for code, o in dayohlc.items():
        if not isinstance(o, dict):
            continue
        c = o.get("close")
        if c is None:
            continue
        d = o.get("date") or date_str
        if (d, code) in seen:
            continue
        rows.append([d, code, "%.4f" % c]); added += 1
    if not added:
        return
    dates = sorted({r[0] for r in rows})
    keep = set(dates[-keep_days:])
    rows = [r for r in rows if r[0] in keep]
    rows.sort(key=lambda r: (r[1], r[0]))
    with open(_PRICEHIST, "w", encoding="utf-8", newline="") as f:
        csv.writer(f).writerows(rows)


def _load_price_hist(maxdays=80):
    """{code:[closes...]} 依日期遞增（最近 maxdays 個交易日）。"""
    if not os.path.exists(_PRICEHIST):
        return {}
    by = {}
    with open(_PRICEHIST, encoding="utf-8", newline="") as f:
        for r in csv.reader(f):
            if len(r) < 3:
                continue
            try:
                by.setdefault(r[1], []).append((r[0], float(r[2])))
            except ValueError:
                pass
    out = {}
    for code, seq in by.items():
        seq.sort()
        out[code] = [c for _, c in seq[-maxdays:]]
    return out


def _lite_tech(ohlc, hist_closes):
    """輕量技術分：今日 K 線/收盤位置/漲跌 +（有歷史時）短均線與動能。回傳 (score, disp)。"""
    if not ohlc:
        return (None, "")
    o, h, l, c, chg = (ohlc.get("open"), ohlc.get("high"), ohlc.get("low"),
                       ohlc.get("close"), ohlc.get("change"))
    subs, tags = [], []
    if None not in (o, h, l, c) and h > l:
        rng = h - l
        body = abs(c - o)
        pos = (c - l) / rng
        tags.append("紅K" if c >= o else "黑K")
        subs.append(A.linmap(pos, 0, 1, 38, 68))
        tags.append("收高檔" if pos >= 0.7 else "收低檔" if pos <= 0.3 else "收中段")
        if (min(o, c) - l) / rng >= 0.5 and body / rng <= 0.35:
            tags.append("長下影")
        elif (h - max(o, c)) / rng >= 0.5 and body / rng <= 0.35:
            tags.append("長上影")
    if chg is not None and c is not None:
        prev = c - chg
        if prev > 0:
            chgp = chg / prev * 100
            subs.append(A.piecewise(chgp, [(-6, 30), (-2, 44), (0, 52), (2, 60), (6, 70)]))
            tags.append("%+.1f%%" % chgp)
    closes = list(hist_closes or [])
    if c is not None and (not closes or closes[-1] != c):   # 收盤快照通常已含今天，別算兩次
        closes = closes + [c]
    if len(closes) >= 11:
        d20 = A.dist_from_ma(closes, min(20, len(closes) - 1))
        if d20 is not None:
            subs.append(A.piecewise(d20, [(-0.1, 40), (0, 52), (0.1, 64)]))
            tags.append("站上均線" if d20 >= 0 else "跌破均線")
        mom = A.pct_change(closes, min(10, len(closes) - 1))
        if mom is not None:
            subs.append(A.piecewise(mom, [(-0.12, 36), (0, 52), (0.12, 66)]))
    else:
        tags.append("均線資料累積中")
    if not subs:
        return (None, "")
    return (round(A.clamp(sum(subs) / len(subs), 10, 90), 1), "・".join(tags[:5]))


def _val_history(code):
    return _load_valh().get(str(code), ([], []))


# ------------------------- 各面向 -------------------------
def _stock_trend(close, hist=None):
    """個股趨勢綜合分：長期趨勢品質(A) + 便宜/逆勢 + 技術動能(C) + K線型態(B)。
    哲學＝『在健康的長期趨勢裡買拉回』：趨勢健康(順勢)拉高、跌深超賣(逆勢)拉高、
    但趨勢轉弱(空頭排列/死亡交叉)會壓低分數，避免接刀。"""
    parts = []

    # 1) 長期趨勢品質（趨勢結構，順勢；不採 mean-reversion）
    tq_subs = []
    align = A.ma_alignment(close)
    if align is not None:
        tq_subs.append(A.linmap(align, -1, 1, 25, 82))
        parts.append("均線" + ("多頭" if align > 0.3 else "空頭" if align < -0.3 else "糾結"))
    slope = (A.ma_slope(close, 200, 20) if len(close) >= 220 else
             A.ma_slope(close, 120, 20) if len(close) >= 140 else None)
    if slope is not None:
        tq_subs.append(A.piecewise(slope * 1000, [(-1, 28), (0, 52), (1, 80)]))
    kind, _g = A.cross(close, 50, 200, lookback=60)
    tq = (sum(tq_subs) / len(tq_subs)) if tq_subs else None
    if tq is not None and kind == "golden":
        tq = min(95.0, tq + 7); parts.append("黃金交叉")
    elif tq is not None and kind == "death":
        tq = max(5.0, tq - 9); parts.append("死亡交叉")

    # 2) 便宜 / 逆勢（距高點 + RSI + 布林）
    dip_subs = []
    dd = A.drawdown_from_high(close, 252)
    if dd is not None:
        dip_subs.append(A.piecewise(dd, [(-0.40, 92), (-0.25, 82), (-0.15, 72),
                                         (-0.08, 60), (-0.03, 50), (0.0, 42)]))
        parts.append("距高 %+.1f%%" % (dd * 100))
    rsi = A.rsi(close, 14)
    if rsi is not None:
        dip_subs.append(A.piecewise(rsi, [(20, 90), (30, 78), (40, 64), (50, 52),
                                          (60, 42), (70, 30), (80, 20)]))
        parts.append("RSI %.0f" % rsi)
    pb = A.bollinger_pctb(close, 20, 2.0)
    if pb is not None:
        dip_subs.append(A.piecewise(pb, [(-0.2, 86), (0, 78), (0.5, 52), (1.0, 28), (1.2, 20)]))
    dip = (sum(dip_subs) / len(dip_subs)) if dip_subs else None

    # 3) 技術動能(MACD) + K 線型態
    tech_subs = []
    _ml, _sig, hgram = A.macd(close)
    if hgram is not None:
        hn = (hgram / close[-1] * 100) if close[-1] else 0.0
        tech_subs.append(A.piecewise(hn, [(-1, 32), (0, 52), (1, 70)]))
        parts.append("MACD" + ("翻紅" if hgram > 0 else "翻黑"))
    if hist:
        ck = A.candle_read(hist.get("open"), hist.get("high"), hist.get("low"),
                           hist.get("close"), hist.get("volume"))
        if ck:
            cs = 50.0
            if ck["long_lower"]:
                cs += 10; parts.append("長下影止跌")
            if ck["new_low20"]:
                cs += 6
            if ck["long_upper"]:
                cs -= 8
            if ck.get("vol_ratio", 1) >= 1.8 and not ck["bull"]:
                cs -= 10; parts.append("爆量長黑")
            tech_subs.append(A.clamp(cs, 20, 80))
    tech = (sum(tech_subs) / len(tech_subs)) if tech_subs else None

    # 加權混合：趨勢品質 0.4 / 便宜逆勢 0.4 / 技術 0.2（缺項自動剔除）
    blend = []
    if tq is not None:
        blend.append((tq, 0.4))
    if dip is not None:
        blend.append((dip, 0.4))
    if tech is not None:
        blend.append((tech, 0.2))
    if not blend:
        return (None, "")
    score = sum(v * w for v, w in blend) / sum(w for _, w in blend)
    return (round(score, 1), "　".join(parts[:5]))


def _stock_exit(close, net5=0, margin_chg=None):
    """離場訊號（給持有者）：趨勢轉弱/跌破均線/高檔回落/籌碼惡化 → 急迫度 0-100。
    與『進場分數』互補：進場看便宜，離場看風險與趨勢破壞。"""
    if len(close) < 60:
        return None
    price = close[-1]
    ma50 = A.sma(close, 50)
    ma200 = A.sma(close, 200)
    rsi_now = A.rsi(close)
    rsi_prev = A.rsi(close[:-5]) if len(close) > 20 else None
    dist200 = A.dist_from_ma(close, 200)
    hi20 = max(close[-20:])
    dd20 = price / hi20 - 1 if hi20 else 0
    dd52 = A.drawdown_from_high(close, 252) or 0
    score, sig = 0, []
    if ma50 and price < ma50:
        score += 35; sig.append("已跌破 50 日均線")
    elif ma50 and price < ma50 * 1.015:
        score += 15; sig.append("逼近 50 日均線")
    if ma200 and price < ma200:
        score += 18; sig.append("跌破 200 日均線")
    elif ma50 and ma200 and ma50 < ma200:
        score += 8; sig.append("均線空頭排列(50<200)")
    if dist200 is not None and dist200 > 0.15 and dd20 < -0.06:
        score += 15; sig.append("高檔回落（距20日高 %.0f%%）" % (dd20 * 100))
    if rsi_now is not None and rsi_prev is not None and rsi_prev > 70 and rsi_now < rsi_prev - 5:
        score += 12; sig.append("RSI 由超買轉弱（%.0f→%.0f）" % (rsi_prev, rsi_now))
    if dd52 < -0.20:
        score += 15; sig.append("距52週高回檔 %.0f%%" % (dd52 * 100))
    if net5 < 0 and margin_chg is not None and margin_chg > 0:
        score += 10; sig.append("法人賣＋散戶加碼（高檔出貨疑慮）")
    score = int(A.clamp(score, 0, 100))
    status = "轉弱明顯" if score >= 55 else "警戒" if score >= 30 else "續抱"
    light = "red" if score >= 55 else "amber" if score >= 30 else "green"
    stop = ("參考線：50 日均線約 %.0f，收盤跌破代表趨勢轉弱" % ma50) if ma50 else ""
    if not sig:
        sig = ["趨勢完好，無明顯離場訊號"]
    return {"score": score, "status": status, "light": light, "signals": sig, "stop": stop}


def _stock_chips(net5, avg_vol, margin_prev, margin_today):
    scores, w = [], []
    inst_disp = mar_disp = ""
    margin_chg = None
    if avg_vol and avg_vol > 0:
        ratio = net5 / avg_vol
        scores.append(A.piecewise(ratio, [(-3, 12), (-1, 32), (-0.3, 44), (0, 50),
                                          (0.5, 62), (1.5, 76), (3, 88), (6, 95)]))
        w.append(1.5)
        inst_disp = "法人近5日 %+.0f 張（約 %.1f 日量）" % (net5 / 1000, ratio)
    if margin_prev and margin_prev > 0 and margin_today is not None:
        margin_chg = margin_today / margin_prev - 1
        scores.append(A.clamp(50 - (margin_chg / 0.05) * 35, 15, 85))
        w.append(1.0)
        mar_disp = "融資 %+.1f%%（%s）" % (margin_chg * 100, "散戶加碼" if margin_chg >= 0 else "散戶減碼")
    if not scores:
        return None, "", ""
    score = sum(s * x for s, x in zip(scores, w)) / sum(w)
    verdict = ""
    if net5 > 0 and margin_chg is not None and margin_chg < 0:
        verdict = "法人買超＋散戶減碼 → 聰明錢進、散戶退（偏多背離）"
    elif net5 < 0 and margin_chg is not None and margin_chg > 0:
        verdict = "法人賣超＋散戶加碼 → 散戶接刀（偏空背離）"
    return score, "　".join(x for x in (inst_disp, mar_disp) if x), verdict


def _stock_valuation(val, code, median_pb, median_yield):
    if not val or val.get("pb") is None:
        return None, ""
    pb, yld = val.get("pb"), val.get("yield")
    pbs, ylds = _val_history(code)
    # 1) 自身歷史百分位（最理想；低 PB 百分位＝相對自己便宜）
    if len(pbs) >= cfg.STOCK_VAL_MIN_HISTORY:
        pb_pct = A.percentile_rank(pb, pbs)
        score = 100 - pb_pct
        parts = ["PB %.2f（自身 %.0f 百分位）" % (pb, pb_pct)]
        if yld is not None and len(ylds) >= cfg.STOCK_VAL_MIN_HISTORY:
            y_pct = A.percentile_rank(yld, ylds)
            score = (score + y_pct) / 2
            parts.append("殖利率自身 %.0f 百分位" % y_pct)
        return score, "　".join(parts) + "（vs 自身歷史）"
    # 2) 相對大盤中位數
    if median_pb:
        ratio = pb / median_pb
        score = A.piecewise(ratio, [(0.5, 82), (1, 58), (2, 46), (4, 34), (8, 24), (15, 16)])
        parts = ["PB %.2f（全市場中位數的 %.1f 倍）" % (pb, ratio)]
        if yld is not None and median_yield:
            yr = yld / median_yield
            score = (score + A.piecewise(yr, [(0.3, 22), (0.7, 40), (1, 55), (1.5, 72), (2.5, 88)])) / 2
            parts.append("殖利率為大盤 %.1f 倍" % yr)
        return score, "　".join(parts) + "（vs 大盤中位數）"
    # 3) 最後退路：絕對門檻
    score = A.piecewise(pb, [(0.8, 90), (1.5, 72), (2.5, 56), (4, 44), (7, 32), (12, 22)])
    return score, "PB %.2f（絕對門檻）" % pb


# ------------------------- 共用資料（一次抓、給所有個股用） -------------------------
def fetch_shared(n_days=None):
    n_days = n_days or cfg.STOCK_INST_DAYS
    net5, got, latest = {}, 0, None
    otc5, otc_got = {}, 0
    d, walked = dt.date.today(), 0
    while got < n_days and walked < 20:
        if d.weekday() < 5:
            ds = d.strftime("%Y%m%d")
            t86 = src.twse_t86(ds)
            if t86:
                for code, row in t86.items():
                    net5[code] = net5.get(code, 0) + (row.get("foreign") or 0) + (row.get("invtrust") or 0)
                otc = src.tpex_t86(ds)
                for code, row in otc.items():
                    otc5[code] = otc5.get(code, 0) + (row.get("foreign") or 0) + (row.get("invtrust") or 0)
                otc_got += bool(otc)
                got += 1
                if latest is None:
                    latest = ds
                time.sleep(0.5)   # 降低 TWSE T86 連續請求被限流的機率
        d -= dt.timedelta(days=1)
        walked += 1
    # 三大法人(T86) 偶發整批回空（限流）→ 用上次成功的快取，避免「推薦 0 檔」
    if net5:
        src._cache_save("net5", {"net5": net5, "latest": latest})
    else:
        cached = src._cache_load("net5") or {}
        net5 = cached.get("net5", {})
        latest = latest or cached.get("latest")
    # 上櫃另存一份：少抓任何一天，5 日合計就不可比，寧可用上次完整的
    if otc5 and otc_got == got:
        src._cache_save("net5otc", {"net5": otc5, "latest": latest})
    else:
        otc5 = (src._cache_load("net5otc") or {}).get("net5", {})
    net5 = {**otc5, **net5}
    # 融資餘額(MI_MARGN) 與 三大法人(T86) 公布時間不同：收盤後 T86 較快、融資餘額較慢，
    # 用 T86 的最新日去抓融資常抓到「當日尚未公布」的空集合。改為往回找最近有融資資料的交易日。
    margin = None
    md = dt.datetime.strptime(latest, "%Y%m%d").date() if latest else dt.date.today()
    for _ in range(8):
        if md.weekday() < 5:
            m = src.twse_margin_all(md.strftime("%Y%m%d"))
            if m:
                margin = {**src.tpex_margin_all(md.strftime("%Y%m%d")), **m}
                break
        md -= dt.timedelta(days=1)
    valuation = src.twse_valuation_all()
    # 併入上櫃(OTC)估值，讓搜尋也涵蓋櫃買股（上市股無 market 欄＝視為 tse）
    otc = src.tpex_valuation_all()
    if valuation and otc and otc.get("stocks"):
        valuation["stocks"].update(otc["stocks"])
    elif otc and otc.get("stocks") and not valuation:
        valuation = otc
    industry = {**src.tpex_industry(), **(src.twse_industry() or {})}
    twii = src.yahoo_history("^TWII", rng="1y")
    # 全市場當日 OHLC（上市＋上櫃）→ 累積收盤快照 + 供輕量技術分
    dayohlc = src.twse_stock_day_all() or {}
    for k, v in (src.tpex_stock_day_all() or {}).items():
        dayohlc.setdefault(k, v)
    _record_prices(dayohlc, latest or dt.date.today().strftime("%Y%m%d"))
    pricehist = _load_price_hist()
    announce = src.twse_announcements() or {}
    return {"net5": net5, "margin": margin or {}, "valuation": valuation,
            "industry": industry, "twii_close": A.clean(twii["close"]) if twii else [],
            "dayohlc": dayohlc, "pricehist": pricehist, "announce": announce,
            "latest": latest}


_THEME_MAP = None


def _theme_map():
    global _THEME_MAP
    if _THEME_MAP is None:
        _THEME_MAP = {}
        for theme, codes in getattr(cfg, "THEMES", {}).items():
            for c in codes:
                _THEME_MAP.setdefault(str(c), []).append(theme)
    return _THEME_MAP


def _tags(code, industry_name):
    themes = _theme_map().get(str(code), [])
    has = bool(themes) or (industry_name in getattr(cfg, "HOT_INDUSTRIES", []))
    return industry_name or "", themes, has


def _tag_text(industry, themes):
    bits = []
    if themes:
        bits.append("題材：" + "、".join(themes))
    if industry:
        bits.append("產業：" + industry)
    return "　".join(bits)


# ------------------------- 計算單一個股 -------------------------
def compute(code, env=None, shared=None, record=True):
    base = str(code).strip().upper().split(".")[0]
    suffix = str(code).split(".")[1] if "." in str(code) else None
    cands = (["%s.%s" % (base, suffix)] if suffix else src.yahoo_symbols(base))

    hist = None
    if not suffix and base in _YH_CACHE:          # recommend() 已抓過就直接用
        hist = _YH_CACHE[base][0]
    if hist is None:
        for c in cands:
            hist = src.yahoo_history(c, rng="2y")
            if hist and A.clean(hist["close"]):
                break
    if not hist or not A.clean(hist["close"]):
        return None
    close = A.clean(hist["close"])
    vols = [v for v in A.clean(hist["volume"]) if v > 0]
    avg_vol = sum(vols[-20:]) / 20 if len(vols) >= 20 else (sum(vols) / len(vols) if vols else None)

    if shared is None:
        shared = fetch_shared()
    if env is None:
        env = _env_score()

    val_all = (shared.get("valuation") or {}).get("stocks", {})
    val = val_all.get(base) or src.twse_stock_valuation(base)
    name = (val or {}).get("name") or base
    industry, themes, has_theme = _tags(base, (shared.get("industry") or {}).get(base, ""))
    median_pb = (shared.get("valuation") or {}).get("median_pb")
    median_yield = (shared.get("valuation") or {}).get("median_yield")

    net5 = shared["net5"].get(base, 0)
    mrow = (shared.get("margin") or {}).get(base) or {}
    margin_prev, margin_today = mrow.get("margin_prev"), mrow.get("margin_today")

    if record and val:
        _record_val(base, val, shared.get("latest") or dt.date.today().strftime("%Y%m%d"))

    margin_chg = (margin_today / margin_prev - 1) if (margin_prev and margin_prev > 0
                                                      and margin_today is not None) else None
    trend_s, trend_disp = _stock_trend(close, hist)
    chips_s, chips_disp, chips_verdict = _stock_chips(net5, avg_vol, margin_prev, margin_today)
    val_s, val_disp = _stock_valuation(val, base, median_pb, median_yield)
    exit_sig = _stock_exit(close, net5, margin_chg)

    comps = []
    if env is not None:
        comps.append(("大盤環境", env, cfg.STOCK_WEIGHTS["env"], "（儀表板綜合分數）"))
    if trend_s is not None:
        comps.append(("個股趨勢", trend_s, cfg.STOCK_WEIGHTS["trend"], trend_disp))
    if chips_s is not None:
        comps.append(("個股籌碼", chips_s, cfg.STOCK_WEIGHTS["chips"], chips_disp))
    if val_s is not None:
        comps.append(("個股估值", val_s, cfg.STOCK_WEIGHTS["valuation"], val_disp))
    if not comps:
        return None
    score = round(sum(s * w for _, s, w, _ in comps) / sum(w for _, _, w, _ in comps), 1)
    band, action, mult = scoring._interpret(score)
    # 重大訊息 / 法說會旗標
    ann = (shared.get("announce") or {}).get(base)
    flag, flagtxt = "", ""
    if ann:
        flag = "📢 法說會" if any(a.get("conf") for a in ann) else "⚠ 重訊"
        flagtxt = ann[0].get("subject", "")
    return {"code": base, "name": name, "price": close[-1], "score": score,
            "band": band, "action": action, "multiplier": mult, "light": _band(score),
            "components": comps, "chips_verdict": chips_verdict, "exit": exit_sig,
            "flag": flag, "flagtxt": flagtxt,
            "industry": industry, "themes": themes, "has_theme": has_theme,
            "kline": _kline_data(hist),
            "generated_at": dt.datetime.now().strftime("%Y-%m-%d %H:%M")}


# ------------------------- K 線資料（近 N 個交易日，含 5/20 均線） -------------------------
def _kline_data(hist, days=None):
    """從 yahoo_history 抽出 K 線畫圖資料：[日期, 開, 收, 低, 高]（ECharts candlestick 順序）
    ＋ 5/20 日均線。回傳 None 代表資料不足不畫圖。均線用「完整序列」算再切尾，
    這樣圖左緣的均線才不會因為樣本不足而斷頭。"""
    days = days or getattr(cfg, "STOCK_KLINE_DAYS", 60)
    if not hist:
        return None
    ts = hist.get("timestamps") or []
    o, h, l, c = (hist.get(k) or [] for k in ("open", "high", "low", "close"))
    n = min(len(ts), len(o), len(h), len(l), len(c))
    if n < 20:
        return None
    rows, closes = [], []
    for i in range(n):
        if None in (ts[i], o[i], h[i], l[i], c[i]):
            continue
        rows.append([dt.datetime.fromtimestamp(ts[i]).strftime("%m/%d"),
                     round(o[i], 2), round(c[i], 2), round(l[i], 2), round(h[i], 2)])
        closes.append(c[i])
    if len(rows) < 20:
        return None
    k = min(days, len(rows))
    cut = len(rows) - k

    def _ma(window):
        # sma_series 長度＝len-window+1（前面缺 window-1 天）→ 左側補 None 對齊 closes，
        # 再切尾。不補齊的話均線會整條左移、與 K 棒對不上。
        s = A.sma_series(closes, window)
        if not s:
            return [None] * k
        full = [None] * (len(closes) - len(s)) + [round(v, 2) for v in s]
        return full[cut:]

    return {"rows": rows[cut:], "ma5": _ma(5), "ma20": _ma(20)}


# ------------------------- 全市場輕量分（給搜尋用，不含趨勢、不抓個股 Yahoo） -------------------------
def compute_lite(code, env, shared):
    val_all = (shared.get("valuation") or {}).get("stocks", {})
    val = val_all.get(code)
    if not val:
        return None
    median_pb = (shared.get("valuation") or {}).get("median_pb")
    median_yield = (shared.get("valuation") or {}).get("median_yield")
    net5 = shared["net5"].get(code, 0)
    mrow = (shared.get("margin") or {}).get(code) or {}
    margin_prev, margin_today = mrow.get("margin_prev"), mrow.get("margin_today")

    ohlc = (shared.get("dayohlc") or {}).get(code)
    # 籌碼輕量版：以融資變化(自身正規化)為主，法人買賣超做微調；
    # 買賣超除以當日成交量，大型股和小型股才能比（1.5 天的量＝滿格）
    chips = None
    margin_chg = None
    if margin_prev and margin_prev > 0 and margin_today is not None:
        margin_chg = margin_today / margin_prev - 1
        chips = A.clamp(50 - (margin_chg / 0.05) * 35, 15, 85)
    vol = (ohlc or {}).get("vol") or 0
    inst_adj = A.clamp(net5 / vol / 1.5 * 12, -12, 12) if net5 and vol > 0 else 0
    if chips is None and net5:
        chips = A.clamp(50 + inst_adj * 1.4, 20, 80)
    elif chips is not None:
        chips = A.clamp(chips + inst_adj, 10, 92)
    val_s, val_disp = _stock_valuation(val, code, median_pb, median_yield)

    # 輕量技術分（今日 K 線 + 收盤位置 + 漲跌 +（累積後）短均線/動能）
    phist = (shared.get("pricehist") or {}).get(code)
    tech_s, tech_disp = _lite_tech(ohlc, phist)
    # 重大訊息 / 法說會旗標
    ann = (shared.get("announce") or {}).get(code)
    flag, flagtxt = "", ""
    if ann:
        if any(a.get("conf") for a in ann):
            flag = "📢 法說會"
        else:
            flag = "⚠ 重訊"
        flagtxt = ann[0].get("subject", "")

    comps, w = [], []
    if env is not None:
        comps.append(env); w.append(cfg.STOCK_WEIGHTS["env"])
    if chips is not None:
        comps.append(chips); w.append(cfg.STOCK_WEIGHTS["chips"])
    if val_s is not None:
        comps.append(val_s); w.append(cfg.STOCK_WEIGHTS["valuation"])
    if tech_s is not None:
        comps.append(tech_s); w.append(cfg.STOCK_WEIGHTS.get("lite_tech", 12))
    if not comps:
        return None
    score = round(sum(s * x for s, x in zip(comps, w)) / sum(w), 1)
    industry, themes, _ = _tags(code, (shared.get("industry") or {}).get(code, ""))

    market = val.get("market", "tse")
    is_otc = market == "otc"
    # 詳細資訊（給搜尋展開用）
    if is_otc and chips is None:
        cd_parts = ["今天沒有這檔的法人/融資資料"]
    else:
        cd_parts = ["法人近5日 %+.0f 張" % (net5 / 1000)]
        if margin_chg is not None:
            cd_parts.append("融資 %+.1f%%（%s）" % (margin_chg * 100, "散戶加碼" if margin_chg >= 0 else "散戶減碼"))
    diverg = ""
    if net5 > 0 and margin_chg is not None and margin_chg < 0:
        diverg = "偏多背離（法人買、散戶退）"
    elif net5 < 0 and margin_chg is not None and margin_chg > 0:
        diverg = "偏空背離（法人賣、散戶追）"
    band, action, mult = scoring._interpret(score)
    # 一句話分析（輕量版，非投資建議）
    bits = []
    if val_s is not None:
        bits.append("估值偏低" if val_s >= 60 else ("估值偏高" if val_s <= 40 else "估值中性"))
    if diverg:
        bits.append(diverg)
    elif chips is not None:
        bits.append("籌碼偏多" if chips >= 58 else ("籌碼偏空" if chips <= 42 else "籌碼中性"))
    elif is_otc:
        bits.append("籌碼資料不足")
    if tech_disp:
        bits.append("技術:" + tech_disp.split("・")[0] + ("・" + tech_disp.split("・")[1]
                    if "・" in tech_disp else ""))
    if themes:
        bits.append("題材:" + "/".join(themes))
    if flag:
        bits.append(flag)
    analysis = "、".join(bits)
    return {"code": code, "name": val.get("name") or code, "score": score,
            "band": band, "action": action, "market": market, "analysis": analysis,
            "env": round(env) if env is not None else None,
            "chips": round(chips) if chips is not None else None,
            "val": round(val_s) if val_s is not None else None,
            "tech": round(tech_s) if tech_s is not None else None, "tech_disp": tech_disp,
            "flag": flag, "flagtxt": flagtxt,
            "industry": industry, "themes": themes,
            "price": val.get("close"), "chips_disp": "　".join(cd_parts),
            "val_disp": val_disp, "diverg": diverg}


# 推薦排序用的 Yahoo 歷史快取（同一次執行內共用；compute() 也會讀，避免同檔重抓）
_YH_CACHE = {}


def _yahoo_2y(code):
    """回傳 (hist, 代碼字尾)；先試該市場的字尾，沒有再試另一個。"""
    if code in _YH_CACHE:
        return _YH_CACHE[code]
    out = (None, None)
    for sym in src.yahoo_symbols(code):
        suf = sym.split(".")[1]
        h = src.yahoo_history(sym, rng="2y")
        time.sleep(0.15)
        if h and A.clean(h.get("close") or []):
            out = (h, suf)
            break
    _YH_CACHE[code] = out
    return out


RANK_FACTORS = [("dd", +1)]   # 推薦排序因子：(特徵, +1 越大越好 / -1 越小越好)。長線版只看近 52 週高


LAST_FUNNEL = {}   # 最近一次 recommend() 各關剩幾檔（名單報告用）


def _rank_feats(hist):
    """推薦排序特徵（只用到最新一根收盤為止；rank_backtest 也呼叫這支，確保回測＝線上）。
    dd    = 距 252 日最高收盤的跌幅（0＝在高點；越接近 0 越好）
    vol   = 近 60 日年化波動（越低越好）
    mom20 = 近 20 日漲跌（過熱/崩跌濾網用）；m6_1 = 6 個月前→1 個月前報酬（只記錄）"""
    px = [v for v in (hist.get("adjclose") or hist.get("close") or []) if v is not None and v == v]
    if len(px) < 252:
        return None
    rets = [px[i] / px[i - 1] - 1 for i in range(len(px) - 60, len(px)) if px[i - 1]]
    if len(rets) < 40:
        return None
    m = sum(rets) / len(rets)
    vol = (sum((r - m) ** 2 for r in rets) / len(rets)) ** 0.5 * (250 ** 0.5)
    return {"mom20": px[-1] / px[-21] - 1, "m6_1": px[-21] / px[-121] - 1, "vol": vol,
            "dd": px[-1] / max(px[-252:]) - 1}


def _rank_ok(f):
    """排序前的濾網：近 20 日漲跌在 [MIN, MAX]、波動 ≤ MAX_VOL。"""
    return (f is not None
            and getattr(cfg, "STOCK_TOP_MIN_MOM20", -0.20) <= f["mom20"] <= getattr(cfg, "STOCK_TOP_MAX_MOM20", 0.20)
            and f["vol"] <= getattr(cfg, "STOCK_TOP_MAX_VOL", 0.80))


def _rank_scores(feats):
    """多因子截面排名平均 → 0~1（1＝最好）。feats 為通過濾網的特徵 list。"""
    n = len(feats)
    if n == 0:
        return []
    tot = [0.0] * n
    for key, sign in RANK_FACTORS:
        order = sorted(range(n), key=lambda i: sign * feats[i][key])
        for rk, i in enumerate(order):
            tot[i] += rk
    den = max(n - 1, 1) * len(RANK_FACTORS)
    return [t / den for t in tot]


def grades(shared):
    """全市場的推薦分數：rec_score 的規則套到今天的資料。"""
    import rec_score
    st, day, net = (shared.get("valuation") or {}).get("stocks", {}), shared.get("dayohlc") or {}, shared.get("net5") or {}
    mom, ind = month_moves(shared)["mom"], shared.get("industry") or {}
    rows = [{"code": c, "name": v.get("name") or c, "ind": ind.get(c, ""), "px": (day.get(c) or {}).get("close") or v.get("close"),
             "vol": (day.get(c) or {}).get("vol"), "mom": mom.get(c), "net5": net.get(c, 0),
             "pb": v.get("pb"), "pe": v.get("pe")}
            for c, v in st.items() if len(c) == 4 and c.isdigit() and c[0] != "0"]
    return rec_score.grade(rows)


def apply_grades(universe, graded):
    """自選、搜尋、個股頁的分項都改用同一套分數，說明文字也一起換。"""
    by = {g["code"]: g for g in graded}
    word = lambda n, v: n + ("強" if v >= 67 else "弱" if v <= 33 else "普通")      # noqa: E731
    for x in universe:
        g = by.get(x["code"])
        x["rec"] = round(g["rec"]) if g else None
        x["tech"], x["chips"], x["val"] = (round(g["t"]), round(g["c"]), round(g["v"])) if g else (None, None, None)
        x["tech_disp"] = "近 4 週 %+.0f%%" % (g["mom"] * 100) if g else ""
        x["val_disp"] = ("股價淨值比 %.2f、本益比 %s" % (g["pb"], "%.1f" % g["pe"] if (g["pe"] or 0) > 0 else "虧損")) if g else ""
        bits = [word("趨勢", g["t"]), word("籌碼", g["c"]), "偏便宜" if g["v"] >= 67 else "偏貴" if g["v"] <= 33 else "價格普通"] if g else []
        x["analysis"] = "、".join(bits + [b for b in (x.get("diverg"), "題材：" + "/".join(x["themes"]) if x.get("themes") else "", x.get("flag")) if b])
    return universe


REC_LOG = os.path.join(cfg.DATA_DIR, "rec_log.json")


def log_picks(picks, day):
    """每個資料日記一次名單，之後才能公開算成績；記過的不改。"""
    try:
        with open(REC_LOG, encoding="utf-8") as f:
            log = json.load(f)
    except (OSError, ValueError):
        log = {}
    if picks and day and day not in log:
        log[day] = [[r["code"], round(r["rec"])] for r in picks]
        with open(REC_LOG, "w", encoding="utf-8") as f:
            json.dump(log, f, ensure_ascii=False)
    return log


def _rec_note() -> str:
    import claims_page
    x = claims_page._load(os.path.join(cfg.BASE_DIR, "docs", "rec_exam.json"))
    base = ("<b>推薦分數</b>越高，越符合條件。<b>退場分數</b>越高，走勢越弱。都是 0 到 100 分，每天更新，不是叫你買賣。")
    how = ("<p>推薦分數是趨勢、籌碼、便宜三項的平均，每項都是和成交金額前 200 大的公司比。趨勢看近 4 週漲跌，籌碼看外資和投信近 5 日買賣超，"
           "便宜看股價淨值比和本益比。只從這 200 檔裡挑，同產業最多 3 檔。</p>")
    head = ""
    if x:
        o = x["20"]
        head = "過去的考試及格。" if o["pass"] else ("<b>過去的考試沒有及格</b>：分數高的，後來沒有比分數低的漲得多。" if round(o["quintile"][0], 3) <= round(o["quintile"][4], 3)
                                                  else "<b>過去的考試沒有及格</b>，分數高不代表會漲。")
        how += ("<p>用 %s 到 %s 考過一次，每月選一次、抱 20 個交易日。前 10 檔扣成本後平均 %+.1f%%，同期 0050 %+.1f%%，200 檔全買 %+.1f%%。"
                "%d 次裡有 %.0f%% 的次數贏過 0050。</p><p>照推薦分數分五組，最高那組平均 %+.1f%%，最低那組 %+.1f%%。</p>"
                "<p>只考上市股票；已經下市的公司不在資料裡，所以數字會偏好。</p>"
                % (o["start"], o["end"], o["pick"] * 100, o["b0050"] * 100, o["pool"] * 100, o["months"], o["win0050"] * 100,
                   o["quintile"][0] * 100, o["quintile"][4] * 100))
    return ('<div class="muted" style="line-height:1.7">%s%s</div><details class="how"><summary>分數怎麼算、過去準不準</summary>%s</details>' % (base, head, how))


_EXIT_JS = """<script>(function(){var q=document.querySelectorAll('[data-ex]');if(!q.length)return;
fetch('exit.json').then(function(r){if(!r.ok)throw 0;return r.json()}).then(function(d){for(var i=0;i<q.length;i++){var r=d.rows[q[i].getAttribute('data-ex')];
if(!r){q[i].textContent='退場 沒有資料';continue}var s=r[0],l=s>=55?['x3','轉弱明顯']:s>=30?['x2','開始轉弱']:['x1','走勢完好'];
q[i].className='pill '+l[0];q[i].innerHTML='退場 <b>'+s+'</b> '+l[1]}}).catch(function(){for(var i=0;i<q.length;i++)q[i].textContent='退場 讀不到'})})();</script>"""


def rec_card(picks, esc):
    """推薦卡：推薦分數、退場分數（網站的 exit.json）和三個分項，檢查在原地展開。"""
    bar = lambda n, v: ('<div><div class="tn">%s <b>%.0f</b></div><div class="tb"><i style="width:%.0f%%"></i></div></div>' % (n, v, v))   # noqa: E731
    rows = "".join(
        '<tr><td><div class="rn"><b>%s</b> <span class="muted">%s・%s</span></div>'
        '<div class="sc2"><span class="pill x0">推薦 <b>%.0f</b></span><span class="pill" data-ex="%s">退場 …</span></div><div class="tm3">%s</div></td>'
        '<td><button type="button" class="mb sm" data-chk="%s" aria-expanded="false" aria-label="檢查%s">檢查</button></td></tr>'
        % (esc(r["name"]), esc(r["code"]), esc(r["ind"] or "—"), r["rec"], esc(r["code"]),
           bar("趨勢", r["t"]) + bar("籌碼", r["c"]) + bar("便宜", r["v"]), esc(r["code"]), esc(r["name"])) for r in picks)
    return ('<div class="section-title">今天分數最高的 10 檔</div><div class="card rl r2">%s<table><tbody>%s</tbody></table></div>%s'
            % (_rec_note(), rows, _EXIT_JS))


def list_details(log, shared):
    """凍結名單（list_live）每檔的報告資料，順序照名單。抓不到的那檔略過。"""
    if not log:
        return []
    cur = log[-1]
    margin = shared.get("margin") or {}
    out = []
    for code, near in cur["picks"]:
        hist, _ = _yahoo_2y(code)
        f = _rank_feats(hist) if hist else None
        r = compute(code, env=None, shared=shared) if f else None
        if not r:
            continue
        r.update({k: f[k] for k in ("mom20", "m6_1", "vol", "dd")})
        r["near"] = near                     # 選股當天離一年高點
        r["ret"], r["ret0050"] = _since(hist, cur["signal"]), _since(_yahoo_2y("0050")[0], cur["signal"])
        r["net5"] = shared["net5"].get(code, 0)
        r["margin_today"] = (margin.get(code) or {}).get("margin_today") or 0
        out.append(r)
    return out


def _since(hist, signal):
    """換股日（訊號日的下一個交易日）收盤到最新收盤的還原報酬；還沒進場回 None。"""
    if not hist:
        return None
    px = [p for t, p in zip(hist["timestamps"], hist["adjclose"], strict=False)
          if p and dt.datetime.fromtimestamp(t, dt.timezone.utc).date().isoformat() > signal]
    return px[-1] / px[0] - 1 if px else None


HOT_MOM = 0.02       # 題材成員平均近 4 週漲幅超過這個才算熱


def month_moves(shared):
    """{code: 近 4 週漲跌}＋起訖日，全市場同一段日期。結果掛在 shared["moves"] 重用。

    用「日期」找 28 天前（約 20 個交易日）的收盤，不用筆數往回數：電腦沒開的日子
    price_hist_all.csv 會缺列，用筆數會不知不覺算到更早以前。原始收盤價，未還原除權息。"""
    if shared.get("moves"):
        return shared["moves"]
    px = {}
    if os.path.exists(_PRICEHIST):
        with open(_PRICEHIST, encoding="utf-8", newline="") as f:
            for r in csv.reader(f):
                if len(r) >= 3:
                    try:
                        px.setdefault(r[0], {})[r[1]] = float(r[2])
                    except ValueError:
                        pass
    out = {"start": None, "end": None, "mom": {}}
    if px:
        # 傍晚上櫃的收盤先公布，最新一天可能只有上櫃：檔數不到平常九成的日子不能當終點（也不能當起點）
        full = 0.9 * max(len(v) for v in px.values())
        px = {d: v for d, v in px.items() if len(v) >= full}
        end = max(px)
        cut = (dt.datetime.strptime(end, "%Y%m%d") - dt.timedelta(days=28)).strftime("%Y%m%d")
        past = [d for d in px if d <= cut]
        if past:
            start = max(past)
            a, b = px[start], px[end]
            out = {"start": start, "end": end,
                   "mom": {c: b[c] / a[c] - 1.0 for c in b if a.get(c)}}
    shared["moves"] = out
    return out


def theme_stats(shared, universe):
    """config.THEMES 每個題材今天的狀況（冷熱都列，不過濾）。

    回傳 [{"theme","members","moms","n","mom","net5","_heat"}]；
    有漲跌資料的成員不足 2 檔時 mom / _heat 為 None（單檔不成題材）。"""
    if not shared or not universe:
        return []
    net5 = shared.get("net5") or {}
    mv = month_moves(shared)["mom"]
    in_pool = {x["code"] for x in universe}
    out = []
    for theme, codes in getattr(cfg, "THEMES", {}).items():
        members = [str(c) for c in codes if str(c) in in_pool]
        moms = {c: mv[c] for c in members if c in mv}
        tot_net = sum((net5.get(c, 0) or 0) for c in members)
        avg = sum(moms.values()) / len(moms) if len(moms) >= 2 else None
        # 動能為主、法人買超封頂加分
        heat = None if avg is None else avg * 100 + min(tot_net / 1000 / 5000, 6)
        out.append({"theme": theme, "members": members, "moms": moms, "n": len(moms),
                    "mom": avg, "net5": tot_net, "_heat": heat})
    return out


def theme_heat(shared, universe, top=3):
    """今日題材熱度：成員平均近 4 週漲幅＋法人合計買超，取前 top 名。

    題材表只負責「命名」；熱度完全由當天資料決定，平均漲幅 ≤ HOT_MOM 的不算熱。"""
    hot = [t for t in theme_stats(shared, universe) if t["mom"] is not None and t["mom"] > HOT_MOM]
    hot.sort(key=lambda t: -t["_heat"])
    return hot[:top]


def faction_picks(shared, universe, n=3):
    """五派選股（觀點頁用）：同一個股票池，三種選法各取前 n 檔（互不重複）。

    順勢＝20日動能強＋站上月線＋法人在買；籌碼＝法人5日追買最兇（散戶未跟加分）；
    價值＝估值子分最高＋法人有買。被動/總經兩派不選股（那是它們的觀點）。
    回傳 {"trend": [...], "chips": [...], "value": [...]}，每檔 {code,name,why}。
    """
    if not shared or not universe:
        return None
    stocks = (shared.get("valuation") or {}).get("stocks", {})
    net5 = shared.get("net5") or {}
    margin = shared.get("margin") or {}
    phist = shared.get("pricehist") or {}
    min_price = getattr(cfg, "STOCK_TOP_MIN_PRICE", 30)
    rows = {x["code"]: x for x in universe}
    taken = set()

    def _mom(code):
        closes = list(phist.get(code) or [])
        px = (stocks.get(code) or {}).get("close")
        if px and (not closes or closes[-1] != px):
            closes = closes + [px]
        m = month_moves(shared)["mom"].get(code)
        if m is None or len(closes) < 11:
            return None, None
        d20 = A.dist_from_ma(closes, min(20, len(closes) - 1))
        return m, d20

    def _base_ok(code):
        px = (stocks.get(code) or {}).get("close") or 0
        return code not in taken and px >= min_price and (net5.get(code, 0) or 0) > 0

    def _fmt_net(code):
        return "法人5日%+.0f張" % ((net5.get(code, 0) or 0) / 1000)

    out = {}
    # 1) 順勢動能榜——順勢派自己的紀律：別追末端妖股、要有真法人背書。
    #    「跟題材」：熱門題材（theme_heat）成員加熱度分，優先站上風口的動能股。
    hot = theme_heat(shared, universe)
    hot_names = [t["theme"] for t in hot]
    tmap = _theme_map()
    cand = []
    for code, x in rows.items():
        if not _base_ok(code):
            continue
        my_hot = next((t for t in tmap.get(code, []) if t in hot_names), None)
        # 風口題材成員門檻放寬（+5%、200張）：早期還沒噴的也看得到；
        # 非題材股維持嚴門檻（+8%、300張）。妖股上限與月線紀律一律不放。
        net_floor = 200_000 if my_hot else 300_000
        mom_floor = 0.05 if my_hot else 0.08
        if (net5.get(code, 0) or 0) < net_floor:
            continue
        m, d20 = _mom(code)
        if m is None or not (mom_floor <= m <= 0.50) or (d20 is not None and d20 < 0):
            continue
        cand.append((m, code, d20, my_hot))
    cand.sort(reverse=True)
    # 保留名額制：三席至少兩席給熱門題材（有合格者才給，不硬塞）
    hot_cand = [c for c in cand if c[3]]
    picks_rows = list(hot_cand[:min(2, n)])
    for c in cand:
        if len(picks_rows) >= n:
            break
        if c not in picks_rows:
            picks_rows.append(c)
    picks_rows.sort(reverse=True)          # 版面仍按動能高→低呈現
    picks = []
    for m, code, d20, my_hot in picks_rows:
        taken.add(code)
        why = ("🔥%s・" % my_hot) if my_hot else ""
        why += "20日%+.0f%%" % (m * 100)
        if d20 is not None and d20 >= 0:
            why += "・站上月線"
        picks.append({"code": code, "name": rows[code]["name"],
                      "why": why + "・" + _fmt_net(code)})
    out["trend"] = picks
    out["hot_themes"] = [{"theme": t["theme"], "mom": t["mom"], "n": t["n"]} for t in hot]
    # 2) 價值便宜榜
    cand = [(x.get("val") or 0, code) for code, x in rows.items()
            if _base_ok(code) and (x.get("val") or 0) >= 60]   # 真便宜才上榜
    cand.sort(reverse=True)
    picks = []
    for v, code in cand[:n]:
        taken.add(code)
        vd = (rows[code].get("val_disp") or "").split("｜")[0].strip()
        picks.append({"code": code, "name": rows[code]["name"],
                      "why": (vd + "・" if vd else "") + _fmt_net(code)})
    out["value"] = picks
    # 3) 籌碼追買榜（候選最多、放最後）
    cand = []
    for code, x in rows.items():
        if not _base_ok(code):
            continue
        mrow = margin.get(code) or {}
        mp, mt = mrow.get("margin_prev"), mrow.get("margin_today")
        mchg = (mt / mp - 1) if (mp and mp > 0 and mt is not None) else None
        smart = 1 if (mchg is not None and mchg <= 0) else 0   # 法人買、散戶沒跟 → 加分
        cand.append(((net5.get(code, 0) or 0) * (1.3 if smart else 1.0), code, mchg))
    cand.sort(reverse=True)
    picks = []
    for _, code, mchg in cand[:n]:
        taken.add(code)
        why = _fmt_net(code)
        if mchg is not None:
            why += "・融資%+.1f%%（散戶%s）" % (mchg * 100, "減碼" if mchg <= 0 else "加碼")
        picks.append({"code": code, "name": rows[code]["name"], "why": why})
    out["chips"] = picks
    return out if any(out.values()) else None


def build_universe(env, shared):
    stocks = (shared.get("valuation") or {}).get("stocks", {})
    out = []
    for code in stocks:
        # 只收純數字代碼（過濾權證/特殊商品）
        if not (code and code.isdigit() and len(code) == 4):
            continue
        r = compute_lite(code, env, shared)
        if r:
            out.append(r)
    for k in ("chips", "val", "tech"):
        for r, p in zip(out, percentiles([r[k] for r in out]), strict=True):
            r[k] = p
    return out


def percentiles(vals):
    """每個值贏過全市場幾 %（同分算一半）；None 保持 None。"""
    xs = sorted(v for v in vals if v is not None)
    n = len(xs)
    return [None if v is None else round(100 * (bisect.bisect_left(xs, v) + bisect.bisect_right(xs, v)) / 2 / n)
            for v in vals]


# ------------------------- 輸出 -------------------------
def analyze(code_input):
    print("查詢 %s …" % code_input)
    r = compute(code_input)
    if not r:
        print("✗ 找不到資料（上櫃股請加 .TWO）。")
        return None
    print("\n" + "=" * 56)
    print(" %s（%s）  收盤 %.2f" % (r["name"], r["code"], r["price"]))
    print(" 個股進場分數：%.1f → %s" % (r["score"], r["band"]))
    print("=" * 56)
    for label, s, w, disp in r["components"]:
        print(" %-8s %5.1f  (權重 %d%%)  %s" % (label, s, w, disp))
    if r["chips_verdict"]:
        print(" ★ " + r["chips_verdict"])
    ex = r.get("exit")
    if ex:
        print(" 離場訊號：%s（急迫度 %d/100）" % (ex["status"], ex["score"]))
        print("   " + "、".join(ex["signals"]))
        if ex["stop"]:
            print("   " + ex["stop"])
    print(" 進場：%s\n ※ 非投資建議。" % r["action"])
    _write_single_html(r)
    return r


def _card_html(r, esc, report=False):
    rows = "".join(
        '<div class="row"><div><b>%s</b> <span class="muted">%d%%</span><br>'
        '<span class="muted" style="font-size:12px">%s</span></div>'
        '<div class="%s" style="font-size:20px;font-weight:700">%.0f</div></div>'
        % (esc(l), w, esc(d), _band(s), s) for l, s, w, d in r["components"])
    verdict = ('<div style="padding:8px 0;color:#2478c8">★ %s</div>' % esc(r["chips_verdict"])) if r["chips_verdict"] else ""
    ex = r.get("exit")
    exit_html = ""
    if ex:
        exit_html = ('<div style="margin-top:8px;padding-top:8px;border-top:1px solid #dbe4ee">'
                     '<b>離場訊號：</b><span class="%s" style="font-weight:700">%s</span>'
                     ' <span class="muted">急迫度 %d/100</span>'
                     '<div class="muted" style="font-size:12px">%s</div>'
                     '<div class="muted" style="font-size:12px">%s</div></div>'
                     % (ex["light"], esc(ex["status"]), ex["score"],
                        esc("、".join(ex["signals"])), esc(ex["stop"])))
    tag = _tag_text(r.get("industry", ""), r.get("themes", []))
    if r.get("hot_theme"):
        _m = r.get("mom20")
        tag = ("🔥%s 風口%s" % (r["hot_theme"], ("・20日%+.0f%%" % (_m * 100)) if _m is not None else "")) + \
              (("｜" + tag) if tag else "")
    tag_html = ('<div style="margin:2px 0 8px"><span style="background:rgba(36,120,200,.10);color:#1d5c9e;'
                'font-size:11.5px;padding:2px 8px;border-radius:6px">%s</span></div>' % esc(tag)) if tag else ""
    flag_html = ('<div style="margin:2px 0 8px"><span style="background:rgba(224,152,40,.12);color:#8a5f14;'
                 'font-size:11.5px;padding:2px 8px;border-radius:6px;border:1px solid rgba(224,152,40,.45)">%s%s</span></div>'
                 % (esc(r.get("flag", "")),
                    (" ｜ " + esc(r["flagtxt"])) if r.get("flagtxt") else "")) if r.get("flag") else ""
    # K 線：資料掛在 data-k（JSON），由頁尾腳本統一渲染；無資料就不出現這塊
    kl = r.get("kline")
    kline_html = ""
    if kl and kl.get("rows"):
        kline_html = ('<div class="kwrap"><div class="kchart" data-k=\'%s\'></div>'
                      '<div class="muted kcap">近 %d 日 K 線・5 日均（藍）／20 日均（橘）</div></div>'
                      % (json.dumps(kl, separators=(",", ":")).replace("'", "&#39;"), len(kl["rows"])))
    return ('<div class="card"><h2>%s <span class="muted">%s ・ 收 %.2f</span>'
            '<span class="score %s">%.1f</span></h2>'
            '<div class="muted" style="margin:-2px 0 4px">進場 %s</div>%s%s%s%s%s%s%s</div>'
            % (esc(r["name"]), esc(r["code"]), r["price"], r["light"], r["score"],
               esc(r["band"]), flag_html, tag_html, kline_html, rows, verdict, exit_html,
               ('<a href="rec_stocks.html#s%s" style="display:block;margin-top:10px;font-weight:700;'
                'text-decoration:none">📄 看這檔的完整報告 →</a>' % esc(r["code"])) if report else ""))


_PAGE_CSS = """<style>
body{margin:0;background:#f5f8fb;color:#17293a;font-family:"Segoe UI","Microsoft JhengHei",system-ui,sans-serif;line-height:1.6}
.wrap{max-width:680px;margin:0 auto;padding:26px 20px 70px}
.wrap.wide{max-width:1320px}
h1{font-size:24px;margin:0 0 2px}.section-title{font-size:15px;font-weight:700;margin:26px 0 12px;padding-left:10px;border-left:3px solid #2478c8}.muted{color:#5f7183;font-size:13.5px}
.pk{display:flex;justify-content:space-between;gap:12px;align-items:baseline;padding:9px 0;font-size:14.5px;border-bottom:1px solid #e8eef4}.pk span{color:#5f7183;font-size:13px}
.rl{display:block!important;padding:16px 18px;font-size:14px}.rl table{display:table;width:100%;border-collapse:collapse}.rl a{font-weight:700;text-decoration:none;font-size:15px}
.rl table td:first-child{width:100%}
.rl tr:not(.mchk){border-top:1px solid #e8eef4}.rl tr:not(.mchk) td{padding:5px 0}.rl td:nth-child(2){text-align:right;white-space:nowrap}.rl td:nth-child(3){width:68px;text-align:right}
.up{color:#c23030}.dn{color:#1a7f4b}.two{display:grid;grid-template-columns:1fr 1fr;gap:12px;margin-bottom:8px}.two span{display:block;font-size:12.5px;color:#5f7183}.two b{font-size:23px;line-height:1.35}
.rl th{font-size:12px;font-weight:400;color:#5f7183;text-align:left;padding:0 0 4px}.rl th:nth-child(2){text-align:right;white-space:nowrap}.rn{font-size:15px;padding-top:4px}
.sc2{display:flex;flex-wrap:wrap;gap:6px;margin:5px 0 7px}.pill{display:inline-block;font-size:13px;line-height:28px;padding:0 10px;border-radius:9px;background:#eef3f8;color:#5f7183;white-space:nowrap}.pill b{font-size:18px;vertical-align:-1px}
.x0{background:#1f6bb0;color:#fff}.x1{background:#e3eef8;color:#1d5c9e}.x2{background:#fbeccd;color:#7a5210}.x3{background:#b3382c;color:#fff}.r2 td:nth-child(2){width:60px;padding-left:8px!important}
.tm3{display:grid;grid-template-columns:repeat(3,1fr);gap:10px;margin:2px 10px 8px 0}.tm3 .tn{font-size:12px;color:#5f7183}.tm3 .tb{height:4px;border-radius:2px;background:#e4ebf2}.tm3 i{display:block;height:4px;border-radius:2px;background:#7fa9d0}
.old{margin-top:18px}.old>summary{min-height:48px;line-height:48px;color:#1f6bb0;font-weight:700;font-size:14px;padding:0 4px}.how summary{min-height:44px;line-height:44px;color:#1f6bb0;font-weight:700;font-size:13.5px}.how p{margin:0 0 10px;font-size:13.5px;line-height:1.7}
.cardgrid{display:grid;grid-template-columns:repeat(auto-fill,minmax(380px,1fr));gap:16px;margin-bottom:8px}
@media(max-width:560px){.cardgrid{grid-template-columns:1fr}.wrap{padding:20px 14px 60px}}
.card{background:#ffffff;border:1px solid #dbe4ee;border-radius:16px;padding:18px 22px}
h2{font-size:18px;margin:0;display:flex;flex-wrap:wrap;align-items:center;gap:4px 8px;white-space:nowrap;min-width:0}
h2 .score{margin-left:auto;font-size:32px;font-weight:800;flex-shrink:0}
.row{display:flex;justify-content:space-between;gap:10px;padding:9px 0;border-bottom:1px solid #e2e9f2;font-size:14.5px}
.kwrap{margin:6px 0 10px}
.kchart{width:100%;height:170px}
.kcap{font-size:11.5px;margin-top:2px}
.green{color:#28c76f}.amber{color:#f6a821}.red{color:#ea5455}a{color:#2478c8}
.searchwrap{position:sticky;top:0;z-index:6;background:rgba(245,248,251,.92);padding:12px 0 8px}
input{width:100%;box-sizing:border-box;padding:13px 15px;border-radius:12px;border:1px solid #dbe4ee;
  background:#ffffff;color:#17293a;font-size:16px;outline:none}
input:focus{border-color:#2478c8}
.sitem{border-bottom:1px solid #dbe4ee}
.srow{display:flex;align-items:center;gap:14px;padding:11px 2px;cursor:pointer}
.srow:hover{background:#eaf1f8}
.srow .nm{flex:1;min-width:0;font-size:15px}.srow .mini{color:#5f7183;font-size:12px}
.srow .sc{font-weight:700;font-size:20px;width:52px;text-align:right}
.srow .ar{color:#6b7686;width:14px;text-align:center}
.sdet{padding:2px 6px 14px;font-size:13.5px}
.sdet .dl{padding:4px 0;color:#3f5468}.sdet .muted{font-size:12.5px}
.sdet .ana{padding:6px 0;color:#17293a;line-height:1.55}
.mk{display:inline-block;font-size:11px;padding:1px 7px;border-radius:6px;vertical-align:1px;font-weight:600}
.mk.tse{background:rgba(91,156,255,.18);color:#2478c8}
.mk.otc{background:rgba(246,168,33,.18);color:#8a5f14}
.green{color:#28c76f}.amber{color:#f6a821}.red{color:#ea5455}
#wl,#res{background:#fff;border:1px solid #dde6ef;border-radius:16px;box-shadow:0 10px 26px rgba(30,60,100,.08);padding:4px 16px}
#wl .sitem:last-child,#res .sitem:last-child{border-bottom:0}#wl .srow .mk{display:none}
#wl .pill,#res .pill{font-size:12px;padding:0 7px}#wl .pill b,#res .pill b{font-size:17px}#wl .wlbtns{gap:9px;margin-left:4px}
#wl .mini,#res .mini{display:flex;gap:14px}#wl .mini span,#res .mini span{min-width:0!important}
.wladd{display:flex;gap:8px;margin:6px 0 10px}
.wladd input{flex:1;min-width:0;padding:10px 14px;border-radius:12px}
.wladd button{padding:10px 18px;border-radius:12px;border:1px solid #cfdae6;
 background:rgba(36,120,200,.14);color:#17293a;font-size:14px;font-weight:600;cursor:pointer;white-space:nowrap}
.wlbtns{display:flex;gap:13px;align-items:center;margin-left:10px}
.wlbtns span{cursor:pointer;color:#8893a6;font-size:14px;user-select:none}
.wlbtns .wlx{color:#ea5455}
.wlstar{cursor:pointer;color:#6b7686;font-size:18px;margin-left:8px;user-select:none}
.wlstar.on{color:#f6c744}
/* 玻璃「＋」浮動鈕：點一下捲到自選輸入框並聚焦（重用 #lglass 液態玻璃濾鏡） */
.fab{position:fixed;right:calc(16px + env(safe-area-inset-right,0px));
 bottom:calc(86px + env(safe-area-inset-bottom,0px));z-index:55;
 width:54px;height:54px;border-radius:50%;border:none;cursor:pointer;padding:0;
 display:flex;align-items:center;justify-content:center;color:#fff;
 background:linear-gradient(180deg, rgba(255,120,205,.34), rgba(255,70,180,.20));
 -webkit-backdrop-filter:url(#lglass) blur(7px) saturate(2);backdrop-filter:url(#lglass) blur(7px) saturate(2);
 box-shadow:0 10px 26px rgba(0,0,0,.5), inset 0 1px .5px rgba(255,255,255,.6), 0 0 0 1px rgba(255,255,255,.18);
 transition:transform .16s, box-shadow .16s;-webkit-tap-highlight-color:transparent}
.fab:active{transform:scale(.9)}
.fab svg{width:26px;height:26px;display:block;filter:drop-shadow(0 2px 8px rgba(224,152,40,.5))}
</style>"""


def _write_single_html(r):
    from dashboard import _esc
    html = ('<!DOCTYPE html><html lang="zh-Hant"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1,maximum-scale=1,user-scalable=no,viewport-fit=cover">'
            '<title>個股 %s</title>%s</head><body><div class="wrap">'
            '<h1>個股進場分數</h1><div class="muted">%s</div>%s'
            '<div class="muted">非投資建議。<a href="index.html">← 回大盤儀表板</a></div>'
            '</div></body></html>'
            % (_esc(r["name"]), _PAGE_CSS, _esc(r["generated_at"]), _card_html(r, _esc)))
    os.makedirs(cfg.OUTPUT_DIR, exist_ok=True)
    path = os.path.join(cfg.OUTPUT_DIR, "stock-%s.html" % r["code"])
    with open(path, "w", encoding="utf-8") as f:
        f.write(html)
    print(" 報告頁：%s" % path)


# K 線渲染：ECharts 延後載入（頁面先顯示分數，不阻塞），且用 IntersectionObserver
# 只畫捲到畫面的圖（一頁十幾張卡，全畫會卡）。載不到 CDN 就靜靜不畫，不影響分數。
_KLINE_JS = """
<script>
(function(){
 var els=[].slice.call(document.querySelectorAll('.kchart[data-k]'));
 if(!els.length)return;
 var UP='#d63838',DOWN='#1f9d55';   // 台股慣例：紅漲綠跌
 function draw(el){
  if(el.__done)return;el.__done=1;
  var d;try{d=JSON.parse(el.getAttribute('data-k'));}catch(e){return;}
  if(!d||!d.rows||!d.rows.length)return;
  var c=echarts.init(el,null,{renderer:'canvas'});
  var dates=d.rows.map(function(r){return r[0];});
  var ohlc=d.rows.map(function(r){return [r[1],r[2],r[3],r[4]];});
  c.setOption({
   animation:false,
   grid:{left:2,right:44,top:8,bottom:16,containLabel:true},
   xAxis:{type:'category',data:dates,boundaryGap:true,
     axisLine:{lineStyle:{color:'#dbe4ee'}},axisTick:{show:false},
     axisLabel:{color:'#8494a5',fontSize:10,interval:Math.max(1,Math.floor(dates.length/4))}},
   yAxis:{scale:true,position:'right',
     axisLine:{show:false},axisTick:{show:false},
     axisLabel:{color:'#8494a5',fontSize:10,margin:6},
     splitLine:{lineStyle:{color:'#eef3f8'}}},
   tooltip:{trigger:'axis',axisPointer:{type:'cross'},confine:true,
     backgroundColor:'rgba(255,255,255,.96)',borderColor:'#dbe4ee',
     textStyle:{color:'#17293a',fontSize:12},
     formatter:function(p){
       var k=null,m5=null,m20=null,dt='';
       p.forEach(function(s){dt=s.axisValue;
         if(s.seriesType==='candlestick')k=s.data;
         else if(s.seriesName==='5日均')m5=s.data;
         else if(s.seriesName==='20日均')m20=s.data;});
       var t=dt;
       if(k)t+='<br>開 '+k[1]+'　收 '+k[2]+'<br>低 '+k[3]+'　高 '+k[4];
       if(m5!=null)t+='<br>5日均 '+m5;
       if(m20!=null)t+='<br>20日均 '+m20;
       return t;}},
   series:[
    {type:'candlestick',data:ohlc,barMaxWidth:9,
     itemStyle:{color:UP,color0:DOWN,borderColor:UP,borderColor0:DOWN}},
    {name:'5日均',type:'line',data:d.ma5,smooth:true,symbol:'none',
     lineStyle:{width:1.2,color:'#2478c8'},connectNulls:false},
    {name:'20日均',type:'line',data:d.ma20,smooth:true,symbol:'none',
     lineStyle:{width:1.2,color:'#e09828'},connectNulls:false}
   ]});
  addEventListener('resize',function(){c.resize();});
 }
 function run(){
  if(typeof IntersectionObserver==='undefined'){els.forEach(draw);return;}
  var io=new IntersectionObserver(function(es){
    es.forEach(function(e){if(e.isIntersecting){draw(e.target);io.unobserve(e.target);}});
  },{rootMargin:'240px'});
  els.forEach(function(el){io.observe(el);});
 }
 function boot(){
  if(window.echarts)return run();
  var s=document.createElement('script');
  s.src='https://cdn.jsdelivr.net/npm/echarts@5.5.0/dist/echarts.min.js';
  s.onload=run;
  s.onerror=function(){var u=document.createElement('script');
    u.src='https://unpkg.com/echarts@5.5.0/dist/echarts.min.js';u.onload=run;
    document.head.appendChild(u);};
  document.head.appendChild(s);
 }
 if(document.readyState!=='loading')boot();else addEventListener('DOMContentLoaded',boot);
})();
</script>"""

_SEARCH_JS = """
<script>
let U=[];
const DEFAULT_WL=__DEFWL__;
const box=document.getElementById('q'), res=document.getElementById('res'), wlBox=document.getElementById('wl');
const byCode={};
function cell(v){return v==null?'-':v;}
function pc(v){return v==null?'（沒有資料）':' '+v+' 分';}
function m3(l,v){return '<span style="display:inline-block;min-width:92px">'+l+' <b>'+(v==null?'—':v)+'</b></span>';}
function esc(s){return (s==null?'':String(s)).replace(/[&<>]/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;'}[c];});}
function mkt(x){return x.m==='otc'?'<span class="mk otc">上櫃</span>':'<span class="mk tse">上市</span>';}
function detail(x){
  var d='<div class="sdet" style="display:none">';
  if(x.a)d+='<div class="ana"><b>分析：</b>'+esc(x.a)+'</div>';
  d+='<div class="dl">收盤 '+cell(x.p)+'　'+mkt(x)+(x.d?'　<span style="color:#2478c8">★ '+esc(x.d)+'</span>':'')+'</div>';
  if(x.t||x.i)d+='<div class="muted">'+(x.t?'題材：'+esc(x.t)+'　':'')+(x.i?'產業：'+esc(x.i):'')+'</div>';
  d+='<div class="muted">籌碼'+pc(x.ch)+'：'+esc(x.cd)+'</div>';
  d+='<div class="muted">便宜'+pc(x.v)+'：'+esc(x.vd)+'</div>';
  if(x.td)d+='<div class="muted">趨勢'+pc(x.tk)+'：'+esc(x.td)+'</div>';
  if(x.fg)d+='<div class="muted" style="color:#8a5f14">'+esc(x.fg)+(x.ft?'：'+esc(x.ft):'')+'</div>';
  return d+'</div>';
}
function tog(el){var d=el.nextElementSibling;if(!d)return;var open=d.style.display!=='none';d.style.display=open?'none':'block';var a=el.querySelector('.ar');if(a)a.textContent=open?'▸':'▾';}
function rowHTML(x,extra){
  var tag=x.t?' <span style="color:#2478c8">['+esc(x.t)+']</span>':(x.i?' <span class="muted">'+esc(x.i)+'</span>':'');
  var fg=x.fg?' <span style="font-size:11px;color:#8a5f14;border:1px solid rgba(224,152,40,.45);border-radius:5px;padding:0 4px">'+esc(x.fg)+'</span>':'';
  return '<div class="sitem"><div class="srow"><div class="ar">▸</div>'+
    '<div class="nm"><b>'+x.c+'</b> '+mkt(x)+' '+esc(x.n)+tag+fg+
    '<div class="sc2">'+(x.r==null?'<span class="pill">推薦 沒有資料</span>':'<span class="pill x0">推薦 <b>'+x.r+'</b></span>')+'<i data-ex></i></div><div class="mini">'+m3('趨勢',x.tk)+m3('籌碼',x.ch)+m3('便宜',x.v)+'</div></div>'+
    (extra||'')+'</div>'+detail(x)+'</div>';
}
/* ===== 自選清單：存在瀏覽器 localStorage，可自行加入/移除/排序 ===== */
function loadWL(){try{var s=localStorage.getItem('myWL');if(s)return JSON.parse(s);}catch(e){}return DEFAULT_WL.slice();}
var WL=loadWL();
function saveWL(){try{localStorage.setItem('myWL',JSON.stringify(WL));}catch(e){}}
function inWL(c){return WL.indexOf(c)>=0;}
function addWL(c){c=(''+c).trim();if(!c)return;if(inWL(c)){renderWL();return;}if(!byCode[c]){alert('找不到代碼 '+c+'（限台股上市/上櫃）');return;}WL.push(c);saveWL();renderWL();refreshStars();}
function rmWL(c){var i=WL.indexOf(c);if(i>=0){WL.splice(i,1);saveWL();renderWL();refreshStars();}}
function moveWL(c,dir){var i=WL.indexOf(c),j=i+dir;if(i<0||j<0||j>=WL.length)return;var t=WL[i];WL[i]=WL[j];WL[j]=t;saveWL();renderWL();}
function refreshStars(){var ss=res.querySelectorAll('.wlstar');for(var k=0;k<ss.length;k++){var c=ss[k].getAttribute('data-c'),on=inWL(c);ss[k].textContent=on?'★':'☆';ss[k].className='wlstar'+(on?' on':'');}}
function wlRow(c){
  var x=byCode[c];
  var btns='<div class="wlbtns"><span class="wlup" data-c="'+c+'">▲</span><span class="wldn" data-c="'+c+'">▼</span><span class="wlx" data-c="'+c+'">✕</span></div>';
  if(!x)return '<div class="sitem"><div class="srow"><div class="ar"></div><div class="nm"><b>'+esc(c)+'</b> <span class="muted">（查無資料）</span></div>'+btns+'</div></div>';
  return rowHTML(x,btns);
}
function renderWL(){
  if(!WL.length){wlBox.innerHTML='<div class="muted" style="padding:8px 0">自選是空的：在上面搜尋個股，按 ☆ 就會加進來。</div>';return;}
  wlBox.innerHTML=WL.map(wlRow).join('');
}
if(wlBox)wlBox.addEventListener('click',function(e){
  var t=e.target,c=t.getAttribute('data-c');
  if(t.classList.contains('wlx')){e.stopPropagation();rmWL(c);return;}
  if(t.classList.contains('wlup')){e.stopPropagation();moveWL(c,-1);return;}
  if(t.classList.contains('wldn')){e.stopPropagation();moveWL(c,1);return;}
  var row=t.closest('.srow');if(row)tog(row);
});
var wlq=document.getElementById('wlq'),wlbtn=document.getElementById('wlbtn');
if(wlbtn)wlbtn.addEventListener('click',function(){addWL(wlq.value);wlq.value='';});
if(wlq)wlq.addEventListener('keydown',function(e){if(e.key==='Enter'){addWL(wlq.value);wlq.value='';}});
if(wlBox)wlBox.innerHTML='<div class="muted" style="padding:8px 0">載入中…</div>';
/* ===== 搜尋 ===== */
function render(list){
  if(!list.length){res.innerHTML='<div class="muted" style="padding:10px 0">查無符合的個股</div>';return;}
  res.innerHTML=list.slice(0,40).map(function(x){
    var star='<span class="wlstar'+(inWL(x.c)?' on':'')+'" data-c="'+x.c+'" title="加入/移出自選">'+(inWL(x.c)?'★':'☆')+'</span>';
    return rowHTML(x,star);
  }).join('')+(list.length>40?'<div class="muted" style="padding:8px 0">…共 '+list.length+' 檔，顯示前 40（縮小範圍看更多）</div>':'');
}
res.addEventListener('click',function(e){
  var t=e.target;
  if(t.classList.contains('wlstar')){e.stopPropagation();var c=t.getAttribute('data-c');if(inWL(c))rmWL(c);else addWL(c);return;}
  var row=t.closest('.srow');if(row)tog(row);
});
box.addEventListener('input',function(){
  const q=box.value.trim();
  if(!q){res.innerHTML='';return;}
  const m=U.filter(function(x){return x.c.indexOf(q)===0 || x.n.indexOf(q)>=0;});
  m.sort(function(a,b){return a.c<b.c?-1:1;});
  render(m);
});
/* ===== 全市場清單外部化：只抓一次 universe.json（SW 快取），個股頁 HTML 大幅瘦身 ===== */
fetch('universe.json').then(function(r){if(!r.ok)throw 0;return r.json();}).then(function(data){
  U=data; for(var i=0;i<U.length;i++)byCode[U[i].c]=U[i];
  if(wlBox)renderWL();
  if(box&&box.value)box.dispatchEvent(new Event('input'));
}).catch(function(){
  if(res)res.innerHTML='<div class="muted" style="padding:10px 0">個股清單載入失敗，請下拉重新整理。</div>';
  if(wlBox)wlBox.innerHTML='<div class="muted" style="padding:8px 0">清單載入失敗，請重新整理。</div>';
});
</script>"""


def list_table(recs, listing, esc):
    """名單：先看整體輸贏，再一檔一列，檢查在原地展開。"""
    rows = "".join(
        '<tr><td><a href="rec_stocks.html#s%s">%s</a> <span class="muted">%s・%s</span></td><td><b class="%s">%s</b></td>'
        '<td><button type="button" class="mb sm" data-chk="%s" aria-expanded="false" aria-label="檢查%s">檢查</button></td></tr>'
        % (esc(r["code"]), esc(r["name"]), esc(r["code"]), esc(r.get("industry") or "—"),
           "" if r["ret"] is None else "up" if r["ret"] >= 0 else "dn", "—" if r["ret"] is None else "%+.1f%%" % (r["ret"] * 100),
           esc(r["code"]), esc(r["name"])) for r in recs)
    rets = [r["ret"] for r in recs if r["ret"] is not None]
    avg = ('<div class="two"><div><span>名單平均</span><b>%+.1f%%</b></div><div><span>同期 0050</span><b>%+.1f%%</b></div></div>'
           % (sum(rets) / len(rets) * 100, recs[0]["ret0050"] * 100)) if rets and recs[0]["ret0050"] is not None else ""
    note = "" if listing.get("counted") else "<b>這一季是試排，不算成績</b>，正式紀錄從 2027 年 1 月開始。"
    return ('<div class="card rl">%s<div class="muted" style="line-height:1.7">%s%s</div><details class="how"><summary>怎麼選、過去準不準</summary>%s</details>'
            '<table><tbody>%s</tbody></table></div>' % (avg, note, _verdict_line(), _how_html(listing, esc), rows))


def _exam():
    import claims_page
    return claims_page._load(claims_page.LIST_REPORT)


def _verdict_line() -> str:
    x = _exam()
    return "" if not x or all(x["pass"]) else "過去的考試沒有及格，只供觀察，<b>大多數人買 0050 就夠了</b>。"


def _how_html(listing, esc) -> str:
    x = _exam()
    txt = ("用 2010～2022 年考過一次：每年約賺 %.1f%%，0050 是 %.1f%%；最大跌幅 %.1f%%，0050 是 %.1f%%。三條標準過了 %d 條。"
           % (x["cagr"]["list"] * 100, x["cagr"]["b0050"] * 100, -x["mdd"]["list"] * 100, -x["mdd"]["b0050"] * 100, sum(x["pass"]))) if x else ""
    return ('<p>成交金額前 100 大、近四季有獲利的上市公司裡，離一年高點最近的 20 檔，每季換一次。這一季的名單在 %s 排出來。</p><p>%s</p>'
            '<p><a href="rec_backtest.html">完整報告</a></p>' % (esc(listing["made"]), txt))


def _page_html(title, nav_html, body, scripts):
    return ('<!DOCTYPE html><html lang="zh-Hant"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1,maximum-scale=1,user-scalable=no,viewport-fit=cover">'
            '<meta http-equiv="refresh" content="%d">'
            '<title>%s</title>%s</head><body>%s<div class="wrap wide">%s</div>%s</body></html>'
            % (getattr(cfg, "STOCKS_REFRESH_SECONDS", 3600), title, _PAGE_CSS, nav_html, body, scripts))


def _watch_html(n, gen, default_wl, nav_html):
    """搜尋＋自選頁。進頁不自動聚焦輸入框：手機鍵盤只在使用者自己點搜尋框時才出現。"""
    body = ('<h1>自選</h1>'
            '<div class="muted">%s 更新・分數都是 0 到 100 分</div>'
            '<div class="searchwrap"><input id="q" type="search" enterkeyhint="search" '
            'placeholder="輸入代碼或名稱（共 %d 檔）" aria-label="搜尋個股" autocomplete="off"></div>'
            '<div id="res"></div>'
            '<div class="section-title">我的自選</div>'
            '<div class="muted" style="margin:-6px 0 8px"><b>推薦分數</b>越高越符合條件，<b>退場分數</b>越高走勢越弱。點一檔看原因。</div>'
            '<div id="wl"></div>'
            '<div class="muted" style="margin-top:14px">自選只存在這台裝置，換手機不會同步。分數算法和「推薦」頁一樣，和成交金額前 200 大的公司比，不代表會漲跌。📢 是近期法說會或重大訊息。'
            '<b>非投資建議</b>。</div>' % (gen, n))
    return _page_html("自選", nav_html, body, _SEARCH_JS.replace("__DEFWL__", default_wl))


def render_stocks_page(recommendations, watchlist, universe, hot=None, listing=None, picks=None):
    """產生 output/stocks.html（長線強勢股名單＋回測）與 output/watch.html（搜尋＋自選）。"""
    from dashboard import _esc, nav, with_pwa
    recommendations = recommendations or []
    watchlist = sorted(watchlist or [], key=lambda r: r["score"], reverse=True)
    gen = (recommendations or watchlist or [{"generated_at": ""}])[0].get("generated_at", "")

    uni = [{"c": x["code"], "n": x["name"], "r": x.get("rec"), "ch": x["chips"], "v": x["val"], "tk": x.get("tech"),
            "td": x.get("tech_disp", ""), "fg": x.get("flag", ""), "ft": x.get("flagtxt", ""),
            "i": x.get("industry", ""), "t": "/".join(x.get("themes", [])),
            "p": x.get("price"), "cd": x.get("chips_disp", ""),
            "vd": x.get("val_disp", ""), "d": x.get("diverg", ""),
            "m": x.get("market", "tse"), "a": x.get("analysis", "")}
           for x in (universe or [])]
    ujson = json.dumps(uni, ensure_ascii=False)
    default_wl = json.dumps([str(c) for c in (getattr(cfg, "STOCK_WATCHLIST", []) or [])])

    sections = heat = ""
    if hot:
        heat = ('<div class="section-title">今日風口</div><div class="card" style="padding:6px 18px">%s'
                '<div class="muted" style="font-size:12.5px;padding:4px 0 8px">題材成員近 4 週平均漲幅，和法人近 5 日買賣超。漲多不等於會繼續漲。</div></div>'
                % "".join('<div class="pk"><b>%s</b><span>%+.0f%%　法人 %+.0f 千張</span></div>'
                          % (_esc(t["theme"]), t["mom"] * 100, t["net5"] / 1e6) for t in hot))
    if recommendations:
        sections += ('<details class="old"><summary>另一份名單：每季強勢股（%s 季）</summary>%s</details>'
                     % (_esc(listing["quarter"].replace("Q", " 年第 ")), list_table(recommendations, listing, _esc)))

    import me
    sections_top = me.block("stk", {"dd": 0, "peak": ""})     # 個股頁不看大盤的線
    body = ('<h1>推薦</h1>'
            '<div class="muted">%s 更新・非投資建議</div>%s%s'
            '%s<div class="muted" style="margin:18px 4px 0"><a href="stock/">熱門台股數據</a></div>'
            % (_esc(gen), '<div id="reclist">' + (rec_card(picks, _esc) if picks else ""), sections_top + heat, sections + "</div>"))

    html = _page_html("推薦", nav("stocks", include_css=True), body, "").replace(
        '<meta http-equiv="refresh" content="%d">' % getattr(cfg, "STOCKS_REFRESH_SECONDS", 3600), "")   # 填到一半不能被重新整理
    os.makedirs(cfg.OUTPUT_DIR, exist_ok=True)
    # 全市場清單外部化成 universe.json（瀏覽器/SW 快取、只抓一次）→ 個股頁 HTML 從 ~600KB 瘦回 ~40KB
    if uni:
        with open(os.path.join(cfg.OUTPUT_DIR, "universe.json"), "w", encoding="utf-8") as f:
            f.write(ujson)
    path = os.path.join(cfg.OUTPUT_DIR, "stocks.html")
    with open(path, "w", encoding="utf-8") as f:
        f.write(with_pwa(html))
    with open(os.path.join(cfg.OUTPUT_DIR, "watch.html"), "w", encoding="utf-8") as f:
        f.write(with_pwa(_watch_html(len(uni), _esc(gen), default_wl, nav("watch", include_css=True))))
    return path


if __name__ == "__main__":
    try:
        sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
    except Exception:
        pass
    if len(sys.argv) < 2:
        print("用法：py -X utf8 stock.py <代碼>   例如：py -X utf8 stock.py 2330")
    else:
        analyze(sys.argv[1])
