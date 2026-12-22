# -*- coding: utf-8 -*-
"""
個股推薦追蹤 & 歷史模擬回測。

① save_today(recs) ─ 每次 main.py 跑完把推薦股存進 data/rec_history.csv
② update_returns()  ─ 對已存的推薦補填「N 日後報酬」
③ track_summary(rows) ─ 真實報酬彙總，給 rec_report.py 用
"""
from __future__ import annotations

import csv
import datetime as dt
import os
import time
from typing import Dict, List, Optional

import analytics as A
import config as cfg
import sources as src

REC_CSV = os.path.join(cfg.DATA_DIR, "rec_history.csv")
BENCH = "0050.TW"          # 基準：元大台灣50
RULE_SINCE = "2026-11-30"   # 現行排序（離一年高點最近）上線日；之前的紀錄是舊規則選的
HORIZONS = [10, 20, 60]   # 追蹤 N 個交易日後的報酬（約 2 週、1 個月、3 個月）
FIELDNAMES = ["date", "code", "name", "score", "close", "themes",
              "ret10", "ret20", "ret60",
              "bench10", "bench20", "bench60",
              "mom20", "m6_1", "vol", "rk", "dd"]   # 入榜原因（2026-11 起記錄，供日後診斷）


# ─────────────── ① 存今日推薦 ───────────────
def _fmt(v):
    return "%.4f" % v if isinstance(v, (int, float)) else ""


def save_today(recs: List[Dict]) -> int:
    """把今日推薦存入 CSV（已存過同日就跳過）。回傳新增筆數。"""
    if not recs:
        return 0
    if dt.date.today().weekday() >= 5:
        return 0   # 週末資料仍是週五的，存了只會灌重複樣本
    today = dt.date.today().isoformat()
    os.makedirs(cfg.DATA_DIR, exist_ok=True)
    existing = set()
    if os.path.exists(REC_CSV):
        with open(REC_CSV, newline="", encoding="utf-8") as f:
            rd = csv.DictReader(f)
            old_rows = list(rd)
            header = rd.fieldnames or []
        for row in old_rows:
            if row.get("date") == today:
                existing.add(row.get("code"))
        if header and header != FIELDNAMES:   # 欄位升級：整檔改寫成新表頭，舊列新欄留空
            with open(REC_CSV, "w", newline="", encoding="utf-8") as f:
                w = csv.DictWriter(f, fieldnames=FIELDNAMES, extrasaction="ignore")
                w.writeheader()
                w.writerows(old_rows)
    if existing:      # 一天只記第一次的名單：盤中重跑名單會變，補進去會變成一天超過 8 檔
        return 0
    new_rows = recs
    write_header = not os.path.exists(REC_CSV) or os.path.getsize(REC_CSV) == 0
    with open(REC_CSV, "a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDNAMES, extrasaction="ignore")
        if write_header:
            w.writeheader()
        for r in new_rows:
            w.writerow({"date": today, "code": r["code"], "name": r.get("name", ""),
                        "score": round(r.get("score", 0), 1),
                        "close": r.get("price") or r.get("close") or "",
                        "themes": "/".join(r.get("themes", []) or []),
                        "ret10": "", "ret20": "", "ret60": "",
                        "bench10": "", "bench20": "", "bench60": "",
                        "mom20": _fmt(r.get("mom20")), "m6_1": _fmt(r.get("m6_1")),
                        "vol": _fmt(r.get("vol")), "rk": _fmt(r.get("_rk")),
                        "dd": _fmt(r.get("dd"))})
    return len(new_rows)


# ─────────────── ② 補填報酬 ───────────────
# 同一次執行內的 Yahoo 歷史快取：同一檔被推薦多天時只抓一次
_SERIES_CACHE: Dict[str, List] = {}


def _series(symbols: List[str]) -> List:
    """回傳 [(date, price), ...]（依序 symbols 試到有資料為止）。
    日期與價格成對過濾 None，避免 A.clean 單獨刪值造成日期錯位。
    價格優先用還原權值 adjclose（報酬含除息），無則退回 close。"""
    key = symbols[0]
    if key in _SERIES_CACHE:
        return _SERIES_CACHE[key]
    out: List = []
    for sym in symbols:
        h = src.yahoo_history(sym, rng="1y")
        time.sleep(0.2)  # 只在真的打 Yahoo 時才等
        if not h:
            continue
        ts = h.get("timestamps") or []
        px = h.get("adjclose") or h.get("close") or []
        for t, v in zip(ts, px):
            if v is None or v != v or not t:
                continue
            try:
                out.append((dt.date.fromtimestamp(t), float(v)))
            except Exception:
                continue
        if out:
            break
    _SERIES_CACHE[key] = out
    return out


def _ret_after(series: List, start_date: dt.date, n_days: int) -> Optional[float]:
    """start_date 當天（或之後第一個交易日）買進、第 n_days 個交易日後的報酬。
    交易日還不夠 n_days 時回傳 None（之後再補），不拿半途價格充數。"""
    idx_start = next((i for i, (d, _) in enumerate(series) if d >= start_date), None)
    if idx_start is None or idx_start + n_days >= len(series):
        return None
    p0 = series[idx_start][1]
    pe = series[idx_start + n_days][1]
    return (pe - p0) / p0 if p0 else None


def _price_after(code: str, start_date: str, n_days: int) -> Optional[float]:
    """（相容舊介面）code 在 start_date 後第 n_days 個交易日的報酬。"""
    try:
        start = dt.date.fromisoformat(start_date)
    except Exception:
        return None
    return _ret_after(_series([code + ".TW", code + ".TWO"]), start, n_days)


def update_returns() -> int:
    """補填 rec_history.csv 中尚未計算報酬的列。回傳更新筆數。"""
    if not os.path.exists(REC_CSV):
        return 0
    with open(REC_CSV, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    updated = 0
    today = dt.date.today()

    for row in rows:
        d_str = row.get("date", "")
        code = row.get("code", "")
        if not d_str or not code:
            continue
        try:
            rec_date = dt.date.fromisoformat(d_str)
        except Exception:
            continue
        # 只處理「已過 n 個交易日（粗估 n*1.4 日曆天）且還沒填」的欄位
        due = [n for n in HORIZONS
               if (not row.get("ret%d" % n) or not row.get("bench%d" % n))
               and (today - rec_date).days >= n * 1.4]
        if not due:
            continue
        changed = False
        for n in due:
            key, bkey = "ret%d" % n, "bench%d" % n
            if not row.get(key):
                ret = _ret_after(_series([code + ".TW", code + ".TWO"]), rec_date, n)
                if ret is not None:
                    row[key] = "%.4f" % ret
                    changed = True
            if not row.get(bkey):
                br = _ret_after(_series([BENCH]), rec_date, n)
                if br is not None:
                    row[bkey] = "%.4f" % br
                    changed = True
        if changed:
            updated += 1

    if updated:
        with open(REC_CSV, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=FIELDNAMES, extrasaction="ignore")
            w.writeheader()
            w.writerows(rows)
    return updated


def load_history() -> List[Dict]:
    if not os.path.exists(REC_CSV):
        return []
    with open(REC_CSV, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def track_summary(rows: List[Dict]) -> Dict:
    """上榜後滿 20 個交易日的真實報酬，現行規則與舊規則分開算。
    0050 同期還沒有資料的列不算（當成 0% 會把超額灌水）；週末列是週五的重複，也不算。"""
    out = {"new": [], "old": []}
    for r in rows:
        try:
            day = dt.date.fromisoformat(r["date"])
            r20, b20 = float(r["ret20"]), float(r["bench20"])
        except (KeyError, TypeError, ValueError):
            continue
        if day.weekday() >= 5:
            continue
        out["new" if r["date"] >= RULE_SINCE else "old"].append(
            {"date": r["date"], "code": r.get("code", ""), "name": r.get("name", ""),
             "ret20": r20, "bench20": b20})

    def agg(xs):
        if not xs:
            return {"n": 0}
        n = len(xs)
        return {"n": n, "ret": sum(x["ret20"] for x in xs) / n, "bench": sum(x["bench20"] for x in xs) / n,
                "win": sum(x["ret20"] > x["bench20"] for x in xs) / n,
                "start": min(x["date"] for x in xs), "end": max(x["date"] for x in xs)}
    return {"new": agg(out["new"]), "old": agg(out["old"]),
            "rows": sorted(out["new"], key=lambda x: x["date"], reverse=True)[:40],
            "n_waiting": sum(1 for r in rows if (r.get("date") or "") >= RULE_SINCE) - len(out["new"])}
