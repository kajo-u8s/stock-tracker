# -*- coding: utf-8 -*-
"""題材：每天存檔（日後驗證用）＋每檔報告的同題材／同產業比較。

題材表是人工維護的，事後回頭看一定偏好已經漲過的股票，所以要驗證「跟著題材買」有沒有用，
只能從現在起存下「當天的題材表與熱度」。存檔前的日子不能補，補了就是偷看答案。
目前只做顯示與記錄，不影響名單排序。
"""
from __future__ import annotations

import csv
import os
from typing import Dict, List, Optional

import config as cfg
import stock

THEME_CSV = os.path.join(cfg.DATA_DIR, "theme_history.csv")
FIELDS = ["date", "start", "theme", "n", "mom", "net5", "heat", "market", "members"]
MIN_PEERS = 5            # 同產業少於這個檔數就不比


def _median(xs: List[float]) -> Optional[float]:
    s = sorted(xs)
    n = len(s)
    return None if not n else s[n // 2] if n % 2 else (s[n // 2 - 1] + s[n // 2]) / 2


def market_move(shared: Dict, universe: List[Dict]) -> Optional[float]:
    mv = stock.month_moves(shared)["mom"]
    return _median([mv[x["code"]] for x in universe if x["code"] in mv])


def save_today(shared: Dict, universe: List[Dict]) -> int:
    """存下所有題材（含冷門）的成員與熱度。date＝資料的交易日，同一天只記第一次。回傳新增列數。"""
    end = stock.month_moves(shared)["end"] if shared and universe else None
    if not end:
        return 0
    exists = os.path.exists(THEME_CSV) and os.path.getsize(THEME_CSV) > 0
    if exists:
        with open(THEME_CSV, newline="", encoding="utf-8") as f:
            if any(r["date"] == end for r in csv.DictReader(f)):
                return 0
    fmt = lambda v: "" if v is None else "%.4f" % v          # noqa: E731
    mkt = market_move(shared, universe)
    rows = [{"date": end, "start": stock.month_moves(shared)["start"], "theme": t["theme"], "n": t["n"],
             "mom": fmt(t["mom"]), "net5": "%.0f" % t["net5"], "heat": fmt(t["_heat"]),
             "market": fmt(mkt), "members": "/".join(t["members"])}
            for t in stock.theme_stats(shared, universe)]
    os.makedirs(cfg.DATA_DIR, exist_ok=True)
    with open(THEME_CSV, "a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        if not exists:
            w.writeheader()
        w.writerows(rows)
    return len(rows)


def _vs_market(mom: float, mkt: Optional[float]) -> str:
    """跟全市場中位數比：大盤普漲時，用固定門檻會把每個題材都說成熱。"""
    d = mom - (mkt or 0.0)
    return "比全市場強" if d > stock.HOT_MOM else "比全市場弱" if d < -stock.HOT_MOM else "跟全市場差不多"


def _rank(code: str, moms: Dict[str, float]) -> int:
    return 1 + sum(1 for v in moms.values() if v > moms[code])


def peers(code: str, shared: Dict, universe: List[Dict]) -> Dict:
    """一檔股票的題材與同產業比較：{"market","start","end","themes":[…],"industry":{…}|None}。"""
    code = str(code)
    m = stock.month_moves(shared)
    name = {x["code"]: x.get("name") or x["code"] for x in universe}
    mkt = market_move(shared, universe)
    themes = []
    for t in stock.theme_stats(shared, universe):
        if code in t["members"] and t["mom"] is not None:
            themes.append({"theme": t["theme"], "mom": t["mom"], "net5": t["net5"], "n": t["n"],
                           "state": _vs_market(t["mom"], mkt),
                           "rank": _rank(code, t["moms"]) if code in t["moms"] else None,
                           "rows": [(c, name[c], v) for c, v in
                                    sorted(t["moms"].items(), key=lambda kv: -kv[1])]})
    ind = next((x.get("industry") for x in universe if x["code"] == code), "") or ""
    same = {x["code"]: m["mom"][x["code"]] for x in universe
            if ind and x.get("industry") == ind and x["code"] in m["mom"]}
    industry = None
    if code in same and len(same) >= MIN_PEERS:
        industry = {"name": ind, "n": len(same), "mom": _median(list(same.values())),
                    "own": same[code], "rank": _rank(code, same)}
    return {"market": mkt, "start": m["start"], "end": m["end"],
            "themes": themes, "industry": industry}
