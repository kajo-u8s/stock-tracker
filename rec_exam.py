"""推薦分數考試（只考一次）。用法：py rec_exam.py <資料夾>

每月最後一個交易日收盤算分，隔一個交易日收盤買，抱 20 個交易日（另列 60 日）。
及格（先寫好）：抱 20 日，扣 0.6% 成本後，前 10 檔平均贏過 0050，也贏過整池平均，而且前後兩半都贏。
分數有沒有意義：把整池依分數分五組，看高分組是不是真的比低分組好；每月分數和報酬的排名相關平均要大於 0，t 值要到 2。
限制：只有上市股票；股價來自現在還在的公司，已下市的不在裡面，所以絕對報酬會偏高（和整池比時兩邊一樣）。
"""
import datetime as dt
import json
import os
import sys

import config as cfg
import rec_score
import sources as src
from rank_backtest import spearman, tstat

COST = 0.006


def num(s):
    try:
        return float(str(s).replace(",", ""))
    except ValueError:
        return None


def main(folder):
    with open(os.path.join(folder, "snap.json"), encoding="utf-8") as f:
        snap = json.load(f)
    with open(os.path.join(cfg.DATA_DIR, "cache_rank_universe.json"), encoding="utf-8") as f:
        db = json.load(f)
    ind = src.twse_industry() or {}
    iso = lambda t: dt.datetime.fromtimestamp(t, dt.timezone.utc).date().isoformat()   # noqa: E731
    days = [iso(t) for t in db["2330"]["t"]]
    pos = {d: i for i, d in enumerate(days)}
    px = {}
    for c, r in db.items():
        if r["m"] == "TWO":
            continue
        a = [None] * len(days)
        for t, p, cl, v in zip(r["t"], r["p"], r["c"], r["v"], strict=False):
            i = pos.get(iso(t))
            if i is not None and p:
                a[i] = (p, cl, v or 0)
        px[c] = a

    def ret(c, i, h):
        a, b = px[c][i + 1] if i + 1 < len(days) else None, px[c][i + 1 + h] if i + 1 + h < len(days) else None
        return b[0] / a[0] - 1 if a and b else None

    out = {}
    for h in (20, 60):
        rows = []
        for d in sorted(snap):
            i, s = pos[d], snap[d]
            if i + 1 + h >= len(days):
                continue
            stocks = []
            for c, (pe, pb, _) in s["val"].items():
                a = px.get(c)
                if not a or not a[i] or not a[i - 20] or c == "0050.TW":
                    continue
                stocks.append({"code": c, "ind": ind.get(c, ""), "px": a[i][1], "vol": a[i][2], "mom": a[i][1] / a[i - 20][1] - 1,
                               "net5": s["net"].get(c, 0), "pe": num(pe), "pb": num(pb)})
            pool = [r for r in rec_score.score(stocks) if ret(r["code"], i, h) is not None]
            if len(pool) < 150:                          # 期末那天的股價還沒收齊（或資料缺一天），整個月不算
                print("略過", h, d, len(pool), len(stocks))
                continue
            pick = rec_score.top(pool)
            m = lambda xs: sum(ret(r["code"], i, h) for r in xs) / len(xs)              # noqa: E731, B023
            k = len(pool) // 5
            rows.append({"d": d, "n": len(pool), "pick": m(pick) - COST, "pool": m(pool), "b": ret("0050.TW", i, h),
                         "q": [m(pool[j * k:(j + 1) * k]) for j in range(5)],
                         "ic": spearman([r["rec"] for r in pool], [ret(r["code"], i, h) for r in pool]),
                         "part": [spearman([r[x] for r in pool], [ret(r["code"], i, h) for r in pool]) for x in "tcv"]})
        av = lambda f, xs: sum(f(x) for x in xs) / len(xs)                               # noqa: E731
        half = [rows[:len(rows) // 2], rows[len(rows) // 2:]]
        o = {"months": len(rows), "start": rows[0]["d"], "end": rows[-1]["d"], "pool_n": av(lambda x: x["n"], rows),
             "pick": av(lambda x: x["pick"], rows), "pool": av(lambda x: x["pool"], rows), "b0050": av(lambda x: x["b"], rows),
             "win0050": av(lambda x: x["pick"] > x["b"], rows),
             "half_vs_0050": [av(lambda x: x["pick"] - x["b"], z) for z in half],
             "half_vs_pool": [av(lambda x: x["pick"] - x["pool"], z) for z in half],
             "t_vs_0050": tstat([x["pick"] - x["b"] for x in rows]), "worst": min(x["pick"] for x in rows),
             "quintile": [av(lambda x, j=j: x["q"][j], rows) for j in range(5)],
             "ic": av(lambda x: x["ic"], rows), "ic_t": tstat([x["ic"] for x in rows]),
             "ic_part": {n: av(lambda x, j=j: x["part"][j], rows) for j, n in enumerate(("trend", "chips", "value"))}}
        o["pass"] = min(o["half_vs_0050"] + o["half_vs_pool"]) > 0
        out[str(h)] = o
    out["generated"] = dt.date.today().isoformat()
    with open(os.path.join(cfg.BASE_DIR, "docs", "rec_exam.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    print(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main(sys.argv[1])
