"""把上市股裡 cache_rank_universe 沒有的（金融、傳產…）補抓 5 年股價，考試範圍才跟網站的名單一樣。"""
import json
import os
import time
from concurrent.futures import ThreadPoolExecutor

import config as cfg
import sources as src

P = os.path.join(cfg.DATA_DIR, "cache_rank_universe.json")
with open(P, encoding="utf-8") as f:
    db = json.load(f)
codes = [c for c in (src._cache_load("stockdayall") or {}) if len(c) == 4 and c.isdigit() and c[0] != "0" and c not in db]


def one(c):
    h = src.yahoo_history(c + ".TW", rng="5y")
    time.sleep(0.15)
    return c, h


with ThreadPoolExecutor(4) as ex:
    for c, h in ex.map(one, codes):
        if h:
            db[c] = {"t": h["timestamps"], "p": h["adjclose"], "c": h["close"], "v": h["volume"], "m": "TW"}
with open(P + ".tmp", "w", encoding="utf-8") as f:
    json.dump(db, f)
os.replace(P + ".tmp", P)
print("缺", len(codes), "補到", sum(c in db for c in codes), "共", len(db))
