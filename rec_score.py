# -*- coding: utf-8 -*-
"""個股推薦分數（2026-12-22 寫定，先寫規則再考試，考完不調）。

範圍：上市櫃普通股、本益比為正、股價 15 元以上、當天成交金額前 200 大，三項資料都有。
分數：三項各自換成「贏過這 200 檔的幾 %」再平均，0～100：
  趨勢＝近 20 個交易日漲跌；籌碼＝外資＋投信近 5 日買賣超（跟網站其他地方一致） ÷ 當天成交量；
  便宜＝股價淨值比和本益比（都越低越好）的平均。不看殖利率。
名單：分數最高 10 檔，同產業最多 3 檔。
考試：py rec_score.py <資料夾>（先抓歷史資料，抓過的不重抓）。
"""
from __future__ import annotations

import bisect
from typing import Dict, List

POOL, TOP, PER_IND, MIN_PRICE = 200, 10, 3, 15


def _pct(v: float, xs: List[float]) -> float:
    """v 贏過 xs（已排序）的幾 %，同分算一半。"""
    return 100 * (bisect.bisect_left(xs, v) + bisect.bisect_right(xs, v)) / 2 / len(xs)


def grade(rows: List[Dict]) -> List[Dict]:
    """rows：{code, ind, px, vol(股), mom, net5(股), pb, pe}。每檔都和「前 200 大」比，回傳有打到分的，pool 標記是否在範圍內。

    範圍外的股票（自選頁查得到）用同一把尺；虧損公司的本益比算最貴。缺任一項就不給分。"""
    has = [r for r in rows if all(r.get(k) is not None for k in ("px", "vol", "mom", "net5", "pb")) and r["vol"] > 0 and r["pb"] > 0]
    ok = [r for r in has if r["px"] >= MIN_PRICE and (r.get("pe") or 0) > 0]
    ok = sorted(ok, key=lambda r: -r["px"] * r["vol"])[:POOL]
    if not ok:
        return []
    inside = {r["code"] for r in ok}
    pe = lambda r: -r["pe"] if (r.get("pe") or 0) > 0 else float("-inf")      # noqa: E731
    mom, chip, pbs, pes = (sorted(f(r) for r in ok) for f in
                           (lambda r: r["mom"], lambda r: r["net5"] / r["vol"], lambda r: -r["pb"], pe))
    cheap = lambda r: (_pct(-r["pb"], pbs) + _pct(pe(r), pes)) / 2              # noqa: E731
    ch = sorted(cheap(r) for r in ok)
    out = []
    for r in has:
        t, c, v = _pct(r["mom"], mom), _pct(r["net5"] / r["vol"], chip), _pct(cheap(r), ch)
        out.append(dict(r, t=t, c=c, v=v, rec=(t + c + v) / 3, pool=r["code"] in inside))
    return sorted(out, key=lambda r: (-r["rec"], r["code"]))


def score(rows: List[Dict]) -> List[Dict]:
    """只回傳範圍內的 200 檔，分數高到低。"""
    return [r for r in grade(rows) if r["pool"]]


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
