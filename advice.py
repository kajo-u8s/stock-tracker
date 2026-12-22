# -*- coding: utf-8 -*-
r"""今天該怎麼做：預設「定額照扣」，只有通過回測的規則才偏離。

第一性原理：讀者要做的決定只有一個——這個月投多少。回測（2020–2026）顯示
「照分數加減碼」在 0050 與 SPY 都輸給無腦定額，所以預設答案就是定額照扣。
偏離規則事先寫死、不調參；strategy_backtest 每天重跑評估，寫進
data/advice_backtest.json，只有在兩個資產、前後兩半段都不輸定額時才採用。
"""
from __future__ import annotations

import json
from typing import Callable, Dict, Iterable, List, Optional, Set, Tuple

Key = Tuple[int, int]

RULES: Dict[str, str] = {
    "deep_dd": "加權距一年高點跌逾 20%",
    "hot_score": "溫度計 ≥ 70",
}
DEEP_DD = -0.20
HOT_SCORE = 70.0
EXTRA_MULT = 2.0

DEFAULT_WHY = "沒有通過回測的訊號叫你改變做法——長期來看，固定定期定額最難被打敗。"


def triggered(rule: str, dd: Optional[float], score: Optional[float]) -> bool:
    if rule == "deep_dd":
        return dd is not None and dd <= DEEP_DD
    if rule == "hot_score":
        return score is not None and score >= HOT_SCORE
    return False


def dd_by_month(closes: List[Tuple[object, float]], keys: Iterable[Key]) -> Dict[Key, float]:
    """每月第一個交易日的「收盤 / 前 252 個收盤最高 − 1」；歷史不足 252 筆的月份略過。"""
    want = set(keys)
    out: Dict[Key, float] = {}
    px: List[float] = []
    for d, p in closes:
        if p is None:
            continue
        px.append(float(p))
        k = (d.year, d.month)
        if k in want and k not in out and len(px) >= 252:
            out[k] = px[-1] / max(px[-252:]) - 1.0
    return out


def evaluate_rule(keys: List[Key], price_map: Dict, trig: Set[Key], simulate: Callable) -> Dict:
    """規則（觸發月投 EXTRA_MULT 倍）vs 無腦定額；全期與前後兩半各比一次 IRR。"""
    def mult(k):
        return EXTRA_MULT if k in trig else 1.0

    def pair(ks):
        if len(ks) < 6:
            return None, None
        return simulate(ks, price_map, mult)["irr"], simulate(ks, price_map, lambda k: 1.0)["irr"]

    half = len(keys) // 2
    irr_rule, irr_dca = pair(keys)
    h1_rule, h1_dca = pair(keys[:half])
    h2_rule, h2_dca = pair(keys[half:])
    return {"irr_rule": irr_rule, "irr_dca": irr_dca, "h1_rule": h1_rule, "h1_dca": h1_dca,
            "h2_rule": h2_rule, "h2_dca": h2_dca, "n_trigger": sum(1 for k in keys if k in trig),
            "n_h1": sum(1 for k in keys[:half] if k in trig), "n_h2": sum(1 for k in keys[half:] if k in trig)}


def adopt(per_asset: Dict[str, Dict]) -> bool:
    """每個資產、全期與前後兩半都不輸定額，且至少觸發過一次，才採用。"""
    if not per_asset:
        return False
    for ev in per_asset.values():
        for a, b in (("irr_rule", "irr_dca"), ("h1_rule", "h1_dca"), ("h2_rule", "h2_dca")):
            if ev.get(a) is None or ev.get(b) is None or ev[a] < ev[b]:
                return False
    return any(ev.get("n_trigger", 0) > 0 for ev in per_asset.values())


def _keep(ic1: Optional[float], ic2: Optional[float]) -> bool:
    return not (ic1 is not None and ic2 is not None and ic1 < 0 and ic2 < 0)


def pillar_verdicts(pillar_hist: Dict[Key, Dict], twii_map: Dict, horizon: int = 6) -> Dict[str, Dict]:
    """各支柱月度分數 vs 加權未來 horizon 個月報酬的 Spearman IC，切前後兩半。"""
    from strategy_backtest import _spearman

    keys = [k for k in sorted(pillar_hist) if k in twii_map]
    idx = {k: i for i, k in enumerate(keys)}
    fwd = {}
    for k in keys:
        j = idx[k] + horizon
        if j < len(keys):
            k2 = keys[j]
            if (k2[0] * 12 + k2[1]) - (k[0] * 12 + k[1]) == horizon:
                fwd[k] = twii_map[k2][2] / twii_map[k][2] - 1.0
    fk = [k for k in keys if k in fwd]
    half = len(fk) // 2
    pillars = sorted({p for v in pillar_hist.values() for p in v if p != "composite"})
    out: Dict[str, Dict] = {}
    for p in pillars:
        ics = []
        for part in (fk[:half], fk[half:]):
            pairs = [(pillar_hist[k][p], fwd[k]) for k in part if p in pillar_hist[k]]
            ics.append(_spearman([a for a, _ in pairs], [b for _, b in pairs]) if len(pairs) >= 6 else None)
        if p == "chips":
            out[p] = {"ic1": ics[0], "ic2": ics[1], "keep": True, "verified": False}
        else:
            out[p] = {"ic1": ics[0], "ic2": ics[1], "keep": _keep(*ics), "verified": True}
    return out


def _evidence(ev: Optional[Dict]) -> str:
    """把回測證據有多薄講清楚；沒有細節就用保守說法。"""
    if not ev or not ev.get("n_trigger"):
        return "證據不厚"
    t = "回測裡只觸發過 %d 個月" % ev["n_trigger"]
    if ev.get("n_h2") == 0:
        t += "，而且都在前半段、後半段一次也沒有"
    return t + "，證據不厚"


def today_advice(dd: Optional[float], score: Optional[float], adopted: List[str],
                 day=None, evidence: Optional[Dict] = None) -> Dict:
    """day＝本月判斷日（第一個交易日）；和回測一樣每月只判斷一次，月中不改。"""
    when = "%d/%d（每月第一個交易日判斷一次）" % (day.month, day.day) if day else ""
    for rule in adopted:
        if rule in RULES and triggered(rule, dd, score):
            return {"action": "定額照扣，有閒錢可以多買一些",
                    "why": ("%s觸發「%s」。這個規則在 0050 與 SPY 的回測都小贏無腦定額，但%s："
                            "只用閒錢，別借錢、別動生活費。"
                            % (when, RULES[rule], _evidence((evidence or {}).get(rule)))),
                    "rule": rule, "mult": EXTRA_MULT}
    why = DEFAULT_WHY
    if day and dd is not None and "deep_dd" in adopted:
        why += "%s加權距一年高點 %.1f%%，沒有到 %.0f%% 的多買門檻。" % (when, dd * 100, DEEP_DD * 100)
    return {"action": "定額照扣", "why": why, "rule": None, "mult": 1.0}


def load_adopted(path: str) -> List[str]:
    try:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        return [k for k, v in (d.get("rules") or {}).items() if v.get("adopted")]
    except Exception:                                    # noqa: BLE001 — 缺檔/壞檔 → 不偏離
        return []


def _load_evidence(path: str) -> Dict[str, Dict]:
    try:
        with open(path, encoding="utf-8") as f:
            return {k: next(iter(v["assets"].values()), {}) for k, v in json.load(f)["rules"].items()}
    except Exception:                                    # noqa: BLE001
        return {}


def month_first(closes: List[Tuple[object, float]]):
    """資料裡最近一個月的第一個交易日 → (日期, 距一年高點)；不足 252 筆回 (日期或 None, None)。"""
    rows = [(d, p) for d, p in closes if p is not None]
    if not rows:
        return None, None
    key = (rows[-1][0].year, rows[-1][0].month)
    day = next(d for d, _ in rows if (d.year, d.month) == key)
    return day, dd_by_month(rows, [key]).get(key)


def for_today(yh: Dict, scores: Dict[str, float], path: str) -> Dict:
    """scores＝{日期 YYYY-MM-DD: 原始分數}；取判斷日當天的分數，沒有就不用分數規則。"""
    import datetime as dt
    h = (yh or {}).get("twii") or {}
    closes = [(dt.datetime.fromtimestamp(t, dt.timezone.utc).date(), p)
              for t, p in zip(h.get("timestamps") or [], h.get("close") or [], strict=False)]
    day, dd = month_first(closes)
    score = (scores or {}).get(day.isoformat()) if day else None
    return today_advice(dd, score, load_adopted(path), day, _load_evidence(path))
