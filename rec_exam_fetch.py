"""推薦分數考試的歷史資料：每月最後一個完整交易週的外資＋投信 5 日買賣超＋當天本益比／淨值比。用法：py rec_exam_fetch.py <資料夾>"""
import datetime as dt
import json
import os
import sys
import time

import config as cfg
import sources as src

OUT = os.path.join(sys.argv[1], "snap.json")


def get(url):
    for k in range(3):
        r = src._get(url, headers=src._TWSE_REFERER, retries=1)
        time.sleep(2.2)
        try:
            j = r.json()
            if j.get("stat") == "OK" and j.get("data"):
                return j
        except Exception:                                    # noqa: BLE001
            pass
        time.sleep(4 * (k + 1))
    return None


with open(os.path.join(cfg.DATA_DIR, "cache_rank_universe.json"), encoding="utf-8") as f:
    ref = json.load(f)["2330"]["t"]
days = [dt.datetime.fromtimestamp(t, dt.timezone.utc).date() for t in ref]
months = {}
for i in range(5, len(days) - 21):
    if days[i].year >= 2023:
        months[days[i].strftime("%Y-%m")] = i                # 每月最後一個交易日
snap = json.load(open(OUT, encoding="utf-8")) if os.path.exists(OUT) else {}
for m, i in months.items():
    d = days[i].isoformat()
    if d in snap:
        continue
    net = {}
    for x in days[i - 4:i + 1]:
        # 不含權證，欄位和 sources.twse_t86 一樣：外資 4、投信 10
        j = get("https://www.twse.com.tw/rwd/zh/fund/T86?date=%s&selectType=ALLBUT0999&response=json" % x.strftime("%Y%m%d"))
        if not j:                                            # 少一天，5 日合計就不可比，整個月不要
            net = None
            break
        for r in j["data"]:
            c = r[0].strip()
            if len(c) == 4 and c.isdigit():
                net[c] = net.get(c, 0) + (src._num(r[4]) or 0) + (src._num(r[10]) or 0)
    v = get("https://www.twse.com.tw/rwd/zh/afterTrading/BWIBBU_d?date=%s&selectType=ALL&response=json" % d.replace("-", "")) if net else None
    if not v:
        print("缺", d, flush=True)
        continue
    fi = v["fields"]
    val = {r[0].strip(): [r[fi.index(x)] for x in ("本益比", "股價淨值比", "殖利率(%)")] for r in v["data"]}
    snap[d] = {"net": net, "val": val}
    with open(OUT + ".tmp", "w", encoding="utf-8") as f:
        json.dump(snap, f)
    os.replace(OUT + ".tmp", OUT)
    print(d, len(net), len(val), flush=True)
print("done", len(snap), flush=True)
