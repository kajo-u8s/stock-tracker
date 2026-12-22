# -*- coding: utf-8 -*-
"""個股推薦度（2026-12-22 寫定，先寫規則再考試，考完不調）。

範圍：上市櫃普通股、本益比為正、股價 15 元以上、當天成交金額前 200 大，三項資料都有。
分數：三項各自換成「贏過這 200 檔的幾 %」再平均，0～100：
  趨勢＝近 20 個交易日漲跌；籌碼＝外資＋投信近 5 日買賣超（跟網站其他地方一致） ÷ 當天成交量；
  便宜＝股價淨值比（越低越好）和殖利率（越高越好）的平均。
名單：分數最高 10 檔，同產業最多 3 檔。
考試：py rec_score.py <資料夾>（先抓歷史資料，抓過的不重抓）。
"""
from __future__ import annotations

import bisect
from typing import Dict, List

POOL, TOP, PER_IND, MIN_PRICE = 200, 10, 3, 15


def _pct(vals: List[float]) -> List[float]:
    xs, n = sorted(vals), len(vals)
    return [100 * (bisect.bisect_left(xs, v) + bisect.bisect_right(xs, v)) / 2 / n for v in vals]


def score(rows: List[Dict]) -> List[Dict]:
    """rows：{code, ind, px, vol(股), mom, net5(股), pb, yld, pe}。回傳整池，分數高到低，附三個分項。"""
    ok = [r for r in rows if all(r.get(k) is not None for k in ("px", "vol", "mom", "net5", "pb", "pe"))
          and r["px"] >= MIN_PRICE and r["vol"] > 0 and r["pe"] > 0 and r["pb"] > 0]
    ok = sorted(ok, key=lambda r: -r["px"] * r["vol"])[:POOL]
    if not ok:
        return []
    t = _pct([r["mom"] for r in ok])
    c = _pct([r["net5"] / r["vol"] for r in ok])
    v = [(a + b) / 2 for a, b in zip(_pct([-r["pb"] for r in ok]), _pct([r.get("yld") or 0 for r in ok]), strict=True)]
    v = _pct(v)
    out = [dict(r, t=a, c=b, v=d, rec=(a + b + d) / 3) for r, a, b, d in zip(ok, t, c, v, strict=True)]
    return sorted(out, key=lambda r: (-r["rec"], r["code"]))


def top(scored: List[Dict]) -> List[Dict]:
    out, n = [], {}
    for r in scored:
        k = r.get("ind") or r["code"]
        if n.get(k, 0) < PER_IND:
            n[k] = n.get(k, 0) + 1
            out.append(r)
        if len(out) == TOP:
            break
    return out
