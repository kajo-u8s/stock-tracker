"""強勢股名單的凍結規則 v1（docs/FROZEN_RULES.md）。考試與線上共用同一份程式。"""
from typing import Dict, List, Optional, Sequence

POOL_N, PICK_N, KEEP_RANK, IND_CAP, LOOKBACK = 100, 20, 30, 4, 252
AMT_DAYS = 20
MAX_MOVE = 0.12          # 台股漲跌幅限制內不可能出現；視為減資或資料錯誤


def clean(adj: Sequence[Optional[float]], limit: float = MAX_MOVE) -> List[Optional[float]]:
    """用還原報酬重組價格：缺值沿用前值，單日超過 ±12% 當 0。開始有價之前是 None。"""
    out: List[Optional[float]] = []
    level = last = None
    for p in adj:
        if p is not None and p > 0:
            if last is None:
                level = 1.0
            else:
                r = p / last - 1
                level *= 1 + (r if abs(r) <= limit else 0.0)
            last = p
        out.append(level)
    return out


def near_high(levels: Sequence[Optional[float]], i: int) -> Optional[float]:
    """第 i 天（含）為止的價格 ÷ 252 日最高；歷史不足回 None。"""
    w = levels[max(0, i - LOOKBACK + 1): i + 1]
    if len(w) < LOOKBACK or w[0] is None or w[-1] is None:
        return None
    return w[-1] / max(w)


def pool(amount: Dict[str, float], profitable: set) -> List[str]:
    """有獲利的股票裡，平均成交金額前 100 大。"""
    ok = [c for c in amount if c in profitable and amount[c] > 0]
    return sorted(ok, key=lambda c: (-amount[c], c))[:POOL_N]


def pick(score: Dict[str, float], industry: Dict[str, str], held: Sequence[str] = ()) -> List[str]:
    """score＝池內離高點分數。原有且仍在前 30 名的先留，再由高到低補滿 20 檔。"""
    rank = sorted(score, key=lambda c: (-score[c], c))
    stay = set(held)
    order = [c for c in rank[:KEEP_RANK] if c in stay] + [c for c in rank if c not in stay or c not in rank[:KEEP_RANK]]
    out, cnt = [], {}
    for c in order:
        ind = industry.get(c)
        if len(out) >= PICK_N:
            break
        if ind and cnt.get(ind, 0) >= IND_CAP:
            continue
        out.append(c)
        if ind:
            cnt[ind] = cnt.get(ind, 0) + 1
    return out
