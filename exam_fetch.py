"""強勢股名單考試：只抓原始資料，不算任何成績。用法：py exam_fetch.py <資料夾> twse|yahoo"""
import datetime as dt
import json
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor

import sources as src

OUT, WHAT = sys.argv[1], sys.argv[2]
START, END = 2010, 2022


def save(name, obj):
    p = os.path.join(OUT, name)
    with open(p + ".tmp", "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False)
    os.replace(p + ".tmp", p)


def load(name):
    try:
        with open(os.path.join(OUT, name), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def hist(sym):
    h = src.yahoo_history(sym, rng="20y")
    time.sleep(0.15)
    if not h:
        return None
    d = [dt.datetime.fromtimestamp(t, dt.timezone.utc).date().isoformat() for t in h["timestamps"]]
    return {"d": d, "c": h["close"], "a": h["adjclose"], "v": h["volume"]}


def signal_days(days):
    """每季第一個交易日的前一個交易日。"""
    out = []
    for i in range(1, len(days)):
        y, m = int(days[i][:4]), days[i][5:7]
        if START <= y <= END and m in ("01", "04", "07", "10") and days[i - 1][5:7] != m:
            out.append(days[i - 1])
    return out


def rows(url):
    for k in range(3):
        r = src._get(url, headers=src._TWSE_REFERER, retries=1)
        time.sleep(2.2)
        try:
            j = r.json()
            if j.get("stat") == "OK":
                return max(j.get("tables") or [j], key=lambda x: len(x.get("data") or []))["data"]
        except Exception:                                    # noqa: BLE001
            pass
        time.sleep(5 * (k + 1))
    return None


if WHAT == "twse":
    ref = hist("0050.TW")
    save("0050.json", ref)
    snap = load("twse.json")
    for d in signal_days(ref["d"]):
        if d in snap:
            continue
        k = d.replace("-", "")
        pe = rows("https://www.twse.com.tw/rwd/zh/afterTrading/BWIBBU_d?date=%s&selectType=ALL&response=json" % k)
        day = rows("https://www.twse.com.tw/rwd/zh/afterTrading/MI_INDEX?date=%s&type=ALLBUT0999&response=json" % k)
        if not pe or not day:
            print("缺", d, bool(pe), bool(day), flush=True)
            continue
        # 本益比欄位位置曾改版，存原始列，解析留給考試程式
        snap[d] = {"pe": pe, "amt": [[r[0], r[1], r[4]] for r in day]}
        save("twse.json", snap)
        print(d, len(pe), len(day), flush=True)
else:
    snap, px = load("twse.json"), load("px.json")
    codes = {str(c) for c in (src.twse_industry() or {})}
    for s in snap.values():
        codes |= {r[0].strip() for r in s["amt"]}
    codes = sorted(c for c in codes if len(c) == 4 and c.isdigit() and c[0] != "0" and c not in px)
    with ThreadPoolExecutor(4) as ex:
        for i, (c, h) in enumerate(zip(codes, ex.map(lambda c: hist(c + ".TW"), codes), strict=True)):
            px[c] = h
            if i % 200 == 0:
                print(i, len(codes), flush=True)
    save("px.json", px)
    print("done", len(px), sum(v is None for v in px.values()), flush=True)
