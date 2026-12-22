"""補考試資料：Yahoo 沒有的（多半已下市）改用 FinMind 公開資料，並用除權息參考價還原。"""
import json
import sys
import time

import sources as src

P = sys.argv[1] + "/px.json"
API = "https://api.finmindtrade.com/api/v4/data?dataset=%s&data_id=%s&start_date=2008-06-01&end_date=2023-03-31"


def get(ds, code):
    r = src._get(API % (ds, code), retries=2)
    time.sleep(0.4)
    return r.json().get("data", []) if r else None


with open(P, encoding="utf-8") as f:
    px = json.load(f)
miss = [c for c in px if not px[c]]
only = sys.argv[2:] or miss
n = 0
for c in only:
    day, div = get("TaiwanStockPrice", c), get("TaiwanStockDividendResult", c)
    if not day or div is None:
        print("無", c, day is None, flush=True)
        continue
    f = {}
    for x in div:
        if x.get("before_price") and x.get("after_price"):
            f[x["date"]] = f.get(x["date"], 1.0) * x["after_price"] / x["before_price"]
    adj, k = [], 1.0
    for x in reversed(day):                       # 由新到舊，除權息日之前的價格乘上還原係數
        adj.append(x["close"] * k if x["close"] else None)
        k *= f.get(x["date"], 1.0)
    px[c] = {"d": [x["date"] for x in day], "c": [x["close"] or None for x in day], "a": adj[::-1],
             "v": [x["Trading_Volume"] for x in day], "src": "finmind"}
    n += 1
with open(P if len(sys.argv) < 3 else sys.argv[1] + "/px_test.json", "w", encoding="utf-8") as f:
    json.dump(px, f)
print("補", n, "/", len(only))
