"""線上名單：每季按凍結規則（list_rule.py）產生一次，存 data/list_v1.json，之後整季不變。

正式紀錄從 2027 年第 1 季開始；在那之前產生的是試排（counted=False），不計入成績。
"""
import datetime as dt
import json
import os
import time

import config as cfg
import list_rule as R
import sources as src

PATH = os.path.join(cfg.DATA_DIR, "list_v1.json")
FIRST_COUNTED = "2027Q1"


def quarter(d: str) -> str:
    return "%sQ%d" % (d[:4], (int(d[5:7]) + 2) // 3)


def load():
    try:
        with open(PATH, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return []


def signal_index(days, today: str) -> int:
    """本季第一個交易日的前一個交易日，在 days 裡的位置。"""
    q = quarter(today)
    return max(i for i, d in enumerate(days) if quarter(d) != q and d < today)


def profitable(day: str):
    """訊號日本益比為正的上市股；抓不到回 None（寧可不出名單也不放寬規則）。"""
    r = src._get("https://www.twse.com.tw/rwd/zh/afterTrading/BWIBBU_d?date=%s&selectType=ALL&response=json"
                 % day.replace("-", ""), headers=src._TWSE_REFERER)
    try:
        d = r.json()
        k = d["fields"].index("本益比")
        return {x[0].strip() for x in d["data"] if (src._num(x[k]) or 0) > 0}
    except Exception:                                        # noqa: BLE001
        return None


def choose(mk, i, prof, industry, held=()):
    amount = {c: sum(s["amt"][i - R.AMT_DAYS + 1:i + 1]) / R.AMT_DAYS for c, s in mk["s"].items()
              if len(c) == 4 and c[0] != "0"}
    score = {c: v for c in R.pool(amount, prof) if (v := R.near_high(mk["s"][c]["p"], i)) is not None}
    return [[c, round(score[c] - 1, 4)] for c in R.pick(score, industry, held)]


def update(today=None):
    """本季還沒有名單就產生；回傳全部紀錄。"""
    import market_data
    today = (today or dt.date.today()).isoformat()
    log = load()
    if log and log[-1]["quarter"] == quarter(today):
        return log
    try:
        with open(market_data.DAILY, encoding="utf-8") as f:
            mk = json.load(f)
    except (OSError, ValueError):
        mk = {"days": []}
    # 行情檔要涵蓋到訊號日：最後一天離今天超過 5 天，或換季後還沒重抓過，就重抓
    stamp = os.path.getmtime(market_data.DAILY) if mk["days"] else 0
    if quarter(dt.date.fromtimestamp(stamp).isoformat()) != quarter(today) or time.time() - stamp > 8 * 86400:
        market_data.refresh()
        with open(market_data.DAILY, encoding="utf-8") as f:
            mk = json.load(f)
    i = signal_index(mk["days"], today)
    prof, industry = profitable(mk["days"][i]), src.twse_industry()
    if not prof or not industry:
        raise RuntimeError("本益比或產業資料抓不到，本季名單下次再產生")
    held = [c for c, _ in log[-1]["picks"]] if log else []
    log.append({"quarter": quarter(today), "signal": mk["days"][i], "made": today,
                "counted": quarter(today) >= FIRST_COUNTED, "picks": choose(mk, i, prof, industry, held)})
    with open(PATH + ".tmp", "w", encoding="utf-8") as f:
        json.dump(log, f, ensure_ascii=False, indent=1)
    os.replace(PATH + ".tmp", PATH)
    return log
