"""強勢股名單考試（2010–2022，只考一次）。用法：py list_exam.py <原始資料夾> <輸出 json>"""
import json
import sys

import list_rule as R
import sources as src

COST = 0.006


def main(folder, out):
    def load(n):
        with open("%s/%s" % (folder, n), encoding="utf-8") as f:
            return json.load(f)
    ref, snap, raw = load("0050.json"), load("twse.json"), load("px.json")
    # 日曆用台積電：0050 的資料 2009-01 才開始，第一季會湊不滿 252 天
    days = [d for d, a in zip(raw["2330"]["d"], raw["2330"]["a"], strict=True) if a]
    pos = {d: i for i, d in enumerate(days)}
    industry = src.twse_industry() or {}

    def align(h):
        m = {d: (a, c, v) for d, a, c, v in zip(h["d"], h["a"], h["c"], h["v"], strict=True)}
        z = [m.get(d, (None, None, None)) for d in days]
        return R.clean([x[0] for x in z]), [(x[1] or 0) * (x[2] or 0) for x in z]
    px = {c: align(h) for c, h in raw.items() if h}
    b0 = dict(zip(ref["d"], ref["a"], strict=True))
    bench = R.clean([b0.get(d) for d in days])

    sig = [d for d in sorted(snap) if d in pos and pos[d] + 1 < len(days)]
    held, hold, cover, log, turn = [], [], [], [], []
    for d in sig:
        i = pos[d]
        amt_day = {r[0].strip(): float(r[2].replace(",", "")) for r in snap[d]["amt"]}
        common = {c for c in amt_day if len(c) == 4 and c.isdigit() and c[0] != "0"}
        # 本益比欄位 2017 年後從第 3 欄移到第 5 欄；用列長度判斷
        prof = set()
        for r in snap[d]["pe"]:
            pe = r[2] if len(r) == 5 else r[5] if len(r) >= 8 else r[4]
            try:
                if float(str(pe).replace(",", "")) > 0:
                    prof.add(r[0].strip())
            except ValueError:
                pass
        amount = {c: sum(px[c][1][i - R.AMT_DAYS + 1:i + 1]) / R.AMT_DAYS for c in common if c in px}
        top = sorted((c for c in common if c in prof), key=lambda c: -amt_day[c])[:R.POOL_N]
        cover.append(sum(c in px and px[c][0][i] is not None for c in top) / len(top))
        p = R.pool(amount, prof)
        score = {c: s for c in p if (s := R.near_high(px[c][0], i)) is not None}
        new = R.pick(score, industry, held)
        turn.append(1 - len(set(new) & set(held)) / len(new) if new else 0)
        held = new
        hold.append((i + 1, new, list(score)))
        log.append({"signal": d, "pool": len(p), "scored": len(score), "picks": new})

    end = max(i for i, d in enumerate(days) if d <= "2022-12-31")

    def curve(which, costed):
        v, out_v = 1.0, {}
        for k, (a, picks, pl) in enumerate(hold):
            b = hold[k + 1][0] if k + 1 < len(hold) else end
            names = picks if which == "pick" else pl
            if costed:
                v *= 1 - COST * turn[k]
            for t in range(a, b + 1):
                out_v[t] = v * sum(px[c][0][t] / px[c][0][a] for c in names) / len(names)
            v = out_v[b]
        return out_v
    P, Q = curve("pick", True), curve("pool", False)
    B = {t: bench[t] / bench[hold[0][0]] for t in P}
    starts = [h[0] for h in hold] + [end]

    def half(c):
        return [c[starts[k + 2]] / c[starts[k]] - 1 for k in range(len(starts) - 2)]

    def mdd(c):
        hi, worst = 0, 0
        for t in sorted(c):
            hi = max(hi, c[t])
            worst = min(worst, c[t] / hi - 1)
        return worst
    hp, hq, hb = half(P), half(Q), half(B)

    def mean(x):
        return sum(x) / len(x)
    yrs = (end - hold[0][0]) / 245
    res = {"start": days[hold[0][0]], "end": days[end], "quarters": len(hold), "n6m": len(hp),
           "avg6m": {"list": mean(hp), "pool": mean(hq), "b0050": mean(hb)},
           "win6m": mean([a > b for a, b in zip(hp, hb, strict=True)]),
           "cagr": {k: c[end] ** (1 / yrs) - 1 for k, c in (("list", P), ("pool", Q), ("b0050", B))},
           "mdd": {"list": mdd(P), "pool": mdd(Q), "b0050": mdd(B)},
           "turnover": mean(turn[1:]), "coverage": {"mean": mean(cover), "min": min(cover)},
           "halves": [mean([a - b for a, b in zip(hp[s], hb[s], strict=True)])
                      for s in (slice(0, len(hp) // 2), slice(len(hp) // 2, None))]}
    yy = starts[::4]
    res["years"] = {days[a][:4]: [round(100 * (c[b] / c[a] - 1)) for c in (P, B)] for a, b in zip(yy, yy[1:], strict=False)}
    res["pass"] = [res["avg6m"]["list"] > res["avg6m"]["b0050"], res["avg6m"]["list"] > res["avg6m"]["pool"],
                   res["mdd"]["list"] > res["mdd"]["b0050"]]
    with open(out, "w", encoding="utf-8") as f:
        json.dump({**res, "log": log}, f, ensure_ascii=False, indent=1)
    print(json.dumps(res, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main(*sys.argv[1:3])
