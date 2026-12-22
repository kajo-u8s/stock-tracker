# -*- coding: utf-8 -*-
r"""今天該怎麼做：預設「定額照扣」，只有通過回測的規則才偏離。

第一性原理：讀者要做的決定只有一個——這個月投多少。回測（2020–2026）顯示
「照分數加減碼」在 0050 與 SPY 都輸給無腦定額，所以預設答案就是定額照扣。
偏離規則事先寫死、不調參；strategy_backtest 每天重跑評估，寫進
data/advice_backtest.json，只有在兩個資產、前後兩半段都不輸定額時才採用。
"""
from __future__ import annotations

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


def for_today(yh: Dict) -> Dict:
    """永遠定額照扣；大盤距一年高點跌逾 20% 時改成提醒別停扣（docs/FROZEN_RULES.md）。"""
    h = (yh or {}).get("twii") or {}
    px = [p for p in h.get("close") or [] if p is not None]
    if len(px) >= 252:
        dd = px[-1] / max(px[-252:]) - 1
        if dd <= DEEP_DD:
            return {"action": "定額照扣，別停", "rule": None, "mult": 1.0,
                    "why": "加權指數距一年高點 %.0f%%。大跌時最常見的錯是停扣，停了就買不到便宜的時候；"
                           "照原本的金額扣就好，不用加碼，也不用猜底。" % (dd * 100)}
    return {"action": "定額照扣", "rule": None, "mult": 1.0,
            "why": "我們驗過跌破月線就賣、均線交叉進出這些方法，都輸給一直抱著 0050。所以不管今天漲跌，照原本的金額扣。"}
