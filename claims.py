"""驗證股市說法：每題一個寫死的測法與判定標準，結果寫 data/claims.json 給 claims.html 用。

判定（寫在看結果之前）：
  進出場類：扣成本後年化報酬，全期與前後兩半都贏「一直抱著 0050」＝成立；只有全期贏＝不穩定；其餘＝不成立。
  預測類：方向或平均報酬的差別，全期與前後兩半都同一邊，而且差距超過 2 個標準誤＝成立；
          同一邊但不到 2 個標準誤＝分不清是不是運氣；其餘＝不成立。
用法：py -X utf8 claims.py          # 重算並寫檔
"""
import datetime as dt
import json
import os
import statistics as st
import time

import config as cfg
import list_rule
import sources as src

OUT = os.path.join(cfg.DATA_DIR, "claims.json")
FOREIGN = os.path.join(cfg.DATA_DIR, "foreign_monthly.json")
SWITCH = 0.00385 / 2            # ETF 買或賣一次：手續費 0.1425% ＋ 賣出稅 0.1% 平均攤
US = {"TSM": .6, "^SOX": .25, "^GSPC": .15}
US_MIN = 0.5
OK, UNSTABLE, NOISE, NO = "成立", "不穩定", "分不清是不是運氣", "不成立"


def series(sym, rng="20y", field="adjclose"):
    h = src.yahoo_history(sym, rng=rng)
    if not h:
        raise RuntimeError("抓不到 %s" % sym)
    day = [dt.datetime.fromtimestamp(t, dt.timezone.utc).date() for t in h["timestamps"]]
    return [(d, o, p) for d, o, p in zip(day, h["open"], h[field], strict=True) if p]


def judge_strategy(full, h1, h2):
    """參數是（策略年化 − 一直抱著的年化）。"""
    return OK if min(full, h1, h2) > 0 else UNSTABLE if full > 0 else NO


def judge_diff(a, b):
    """a、b：兩組報酬，各自按時間排好。預期 a 的平均高於 b。"""
    def gap(x, y):
        return st.mean(x) - st.mean(y)
    na, nb = len(a) // 2, len(b) // 2
    g = gap(a, b)
    if min(g, gap(a[:na], b[:nb]), gap(a[na:], b[nb:])) <= 0:
        return NO
    se = (st.variance(a) / len(a) + st.variance(b) / len(b)) ** .5
    return OK if g > 2 * se else NOISE


def judge_rate(hits, base):
    """hits：按時間排好的 0/1；要在全期與兩半都高於基準。"""
    n = len(hits)
    r = [st.mean(x) - base for x in (hits, hits[:n // 2], hits[n // 2:])]
    if min(r) <= 0:
        return NO
    return OK if r[0] > 2 * (base * (1 - base) / n) ** .5 else NOISE


def _cagr(r, days):
    v = 1.0
    for x in r:
        v *= 1 + x
    return v ** (245 / days) - 1


def _mdd(r):
    v = hi = 1.0
    worst = 0.0
    for x in r:
        v *= 1 + x
        hi = max(hi, v)
        worst = min(worst, v / hi - 1)
    return worst


def ma_strategy(px, on):
    """on(i)＝第 i 天收盤後要不要持有；隔天收盤才換，避免偷看。"""
    ret, base, held, trades = [], [], None, 0
    for i in range(61, len(px)):
        want = on(i - 2)
        r = px[i] / px[i - 1] - 1
        cost = SWITCH if held is not None and want != held else 0
        trades += bool(cost)
        ret.append((r if want else 0.0) - cost)
        base.append(r)
        held = want
    n = len(ret)
    h = n // 2
    d = [_cagr(ret[s], len(ret[s])) - _cagr(base[s], len(base[s]))
         for s in (slice(None), slice(0, h), slice(h, None))]
    return {"list": _cagr(ret, n), "base": _cagr(base, n), "mdd": _mdd(ret), "base_mdd": _mdd(base),
            "trades": trades, "verdict": judge_strategy(*d)}


def ma_claims(rows):
    lv = list_rule.clean([p for _, _, p in rows])

    def ma(i, n):
        return sum(lv[i - n + 1:i + 1]) / n
    span = "%s ~ %s" % (rows[61][0], rows[-1][0])
    return ({**ma_strategy(lv, lambda i: lv[i] >= ma(i, 20)), "period": span},
            {**ma_strategy(lv, lambda i: ma(i, 5) >= ma(i, 20)), "period": span})


def us_claim():
    rets = {}
    for s in US:
        x = series(s, "5y", "close")
        rets[s] = {x[i][0]: x[i][2] / x[i - 1][2] - 1 for i in range(1, len(x))}
    tw = [r for r in series("^TWII", "5y", "close") if r[1]]
    ups, base_open, base_close = [], [], []
    for i in range(1, len(tw)):
        p, (d, o, c) = tw[i - 1][2], tw[i]
        base_open.append(o > p)
        base_close.append(c > p)
        nights = [x for x in rets["TSM"] if tw[i - 1][0] <= x < d and all(x in rets[s] for s in US)]
        if nights and 100 * sum(US[s] * rets[s][max(nights)] for s in US) >= US_MIN:
            ups.append((o > p, c > p, c / o - 1))
    return {"n": len(ups), "open": st.mean(u[0] for u in ups), "close": st.mean(u[1] for u in ups),
            "after_open": st.mean(u[2] for u in ups), "after_open_up": st.mean(u[2] > 0 for u in ups),
            "base_open": st.mean(base_open), "base_close": st.mean(base_close),
            "verdict": judge_rate([int(u[1]) for u in ups], st.mean(base_close)),
            "period": "%s ~ %s" % (tw[1][0], tw[-1][0])}


def month_ends(rows):
    m = {}
    for d, _, p in rows:
        m[(d.year, d.month)] = p
    k = sorted(m)[:-1]                       # 最後一個月還沒走完，不算
    return {k[i]: m[k[i]] / m[k[i - 1]] - 1 for i in range(1, len(k))}


def season_claim(rows):
    r = month_ends(rows)
    weak = [r[k] for k in sorted(r) if k[1] in (5, 6)]
    rest = [r[k] for k in sorted(r) if k[1] not in (5, 6)]
    return {"weak": st.mean(weak), "rest": st.mean(rest), "n": len(weak), "weak_up": st.mean(x > 0 for x in weak),
            "by_month": [st.mean(r[k] for k in r if k[1] == m) for m in range(1, 13)],
            "verdict": judge_diff(rest, weak), "period": "%d-%02d ~ %d-%02d" % (*min(r), *max(r))}


def fetch_foreign(start=2009):
    """每月外資買賣超（元）。已有的月份不重抓。"""
    try:
        with open(FOREIGN, encoding="utf-8") as f:
            db = json.load(f)
    except (OSError, ValueError):
        db = {}
    today = dt.date.today()
    for y in range(start, today.year + 1):
        for m in range(1, 13):
            k = "%d-%02d" % (y, m)
            if (y, m) >= (today.year, today.month) or k in db:
                continue
            r = src._get("https://www.twse.com.tw/rwd/zh/fund/BFI82U?type=month&monthDate=%d%02d01&response=json"
                         % (y, m), headers=src._TWSE_REFERER, retries=2)
            time.sleep(2.2)
            try:
                rows = r.json()["data"]
                # 2017-12 起外資拆成兩列（不含自營商／外資自營商），加總才前後一致
                db[k] = sum(float(x[3].replace(",", "")) for x in rows if x[0].startswith("外資"))
            except Exception:                                # noqa: BLE001
                continue
    with open(FOREIGN, "w", encoding="utf-8") as f:
        json.dump(db, f)
    return db


def foreign_claim(rows, db):
    r = month_ends(rows)
    buy, sell = [], []
    for k in sorted(r):
        prev = "%d-%02d" % ((k[0], k[1] - 1) if k[1] > 1 else (k[0] - 1, 12))
        if prev in db:
            (buy if db[prev] > 0 else sell).append(r[k])
    return {"buy": st.mean(buy), "sell": st.mean(sell), "n_buy": len(buy), "n_sell": len(sell),
            "buy_up": st.mean(x > 0 for x in buy), "sell_up": st.mean(x > 0 for x in sell),
            "verdict": judge_diff(buy, sell), "period": "%d-%02d ~ %d-%02d" % (*min(r), *max(r))}


def run(foreign=True):
    etf, twii = series("0050.TW"), series("^TWII", "30y", "close")
    # Yahoo 的 0050 在 2014-01 有未還原的斷點（一天 −75%），用同一套規則清掉
    etf = [(d, o, v) for (d, o, _), v in zip(etf, list_rule.clean([p for _, _, p in etf]), strict=True)]
    ma20, cross = ma_claims(etf)
    res = {"generated": dt.date.today().isoformat(), "ma20": ma20, "cross": cross,
           "us": us_claim(), "season": season_claim(twii)}
    if foreign:
        res["foreign"] = foreign_claim(etf, fetch_foreign())
    return res


if __name__ == "__main__":
    out = run()
    with open(OUT + ".tmp", "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    os.replace(OUT + ".tmp", OUT)
    print(json.dumps(out, ensure_ascii=False, indent=1))
