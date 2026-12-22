"""全市場 5 年行情，每週抓一次。給兩個地方用：
  output/prices.json：週收盤（還原權息），「算你有沒有贏 0050」在瀏覽器裡算
  data/market_daily.json：近一年多的日資料，凍結名單每季選股用
"""
import datetime as dt
import json
import os
import time
from concurrent.futures import ThreadPoolExecutor

import config as cfg
import list_rule
import sources as src

DAILY = os.path.join(cfg.DATA_DIR, "market_daily.json")
PRICES = os.path.join(cfg.OUTPUT_DIR, "prices.json")
KEEP_DAYS = 420
N_ETF = 80


def _write(path, obj):
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(path + ".tmp", path)


def _codes():
    """[(代碼, 名稱, yahoo 代碼)]：上市櫃普通股＋成交量最大的 80 檔 ETF。"""
    val = (src.twse_valuation_all() or {}).get("stocks", {})
    out = [(c, v.get("name") or c, src.yahoo_symbols(c)[0]) for c, v in val.items() if len(c) == 4 and c.isdigit()]
    have = {c for c, _, _ in out}
    r = src._get("https://openapi.twse.com.tw/v1/exchangeReport/STOCK_DAY_ALL")
    rows = r.json() if r else []
    etf = [x for x in rows if x["Code"].startswith("00") and x["Code"] not in have]
    etf.sort(key=lambda x: -(src._f(x.get("TradeValue")) or 0))
    out += [(x["Code"], x["Name"].strip(), x["Code"] + ".TW") for x in etf[:N_ETF]]
    otc = src._get("https://www.tpex.org.tw/openapi/v1/tpex_mainboard_daily_close_quotes")
    for x in (otc.json() if otc else []):
        c = str(x.get("SecuritiesCompanyCode") or "").strip()
        if len(c) == 4 and c.isdigit() and c not in have:
            out.append((c, x["CompanyName"].strip(), c + ".TWO"))
            have.add(c)
    if not any(c == "0050" for c, _, _ in out):
        out.append(("0050", "元大台灣50", "0050.TW"))
    return out


def week_ends(days):
    return [d for i, d in enumerate(days)
            if i + 1 == len(days) or dt.date.fromisoformat(d).isocalendar()[:2]
            != dt.date.fromisoformat(days[i + 1]).isocalendar()[:2]]


def compact(levels):
    """[None, None, 1.0, 1.02…] → [起點, "1000,1020,…"]；最低點定為 1000，誤差 0.05% 內。"""
    first = next((i for i, v in enumerate(levels) if v is not None), None)
    if first is None:
        return None
    lo = min(levels[first:])
    return [first, ",".join(str(round(v / lo * 1000)) for v in levels[first:])]


def refresh():
    codes = _codes()

    def one(x):
        h = src.yahoo_history(x[2], rng="5y")
        time.sleep(0.15)
        return x, h
    raw = {}
    with ThreadPoolExecutor(4) as ex:
        for (c, name, sym), h in ex.map(one, codes):
            if h and h["timestamps"]:
                day = [dt.datetime.fromtimestamp(t, dt.timezone.utc).date().isoformat() for t in h["timestamps"]]
                raw[c] = (name, sym, dict(zip(day, zip(h["adjclose"], h["close"], h["volume"], strict=True), strict=True)))
    old = 0
    try:
        with open(PRICES, encoding="utf-8") as f:
            old = len(json.load(f)["s"])
    except (OSError, ValueError, KeyError):
        pass
    if "0050" not in raw or len(raw) < max(0.9 * old, 0.8 * len(codes)):
        raise SystemExit("行情只抓到 %d／%d 檔，保留舊資料" % (len(raw), len(codes)))
    days = sorted(d for d, v in raw["0050"][2].items() if v[0])
    weeks = week_ends(days)
    wpos = [days.index(w) for w in weeks]
    prices, daily = {}, {}
    for c, (name, sym, m) in raw.items():
        z = [m.get(d, (None, None, None)) for d in days]
        lv = list_rule.clean([x[0] for x in z], 0.25 if c.startswith("00") else list_rule.MAX_MOVE)
        k = compact([lv[i] for i in wpos])
        if k:
            prices[c] = [name, *k]
        if sym.endswith(".TW"):
            daily[c] = {"p": [round(v, 5) if v else None for v in lv[-KEEP_DAYS:]],
                        "amt": [round((x[1] or 0) * (x[2] or 0)) for x in z[-KEEP_DAYS:]]}
    _write(PRICES, {"w": weeks, "s": prices})
    _write(DAILY, {"days": days[-KEEP_DAYS:], "s": daily})
    print("行情：%d 檔，%s ~ %s" % (len(prices), weeks[0], weeks[-1]))


if __name__ == "__main__":
    refresh()
