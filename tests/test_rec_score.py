import rec_score as R
import stock


def _r(code, **k):
    return dict({"code": code, "name": code, "ind": code, "px": 100.0, "vol": 1000, "mom": 0.0, "net5": 0, "pb": 2.0, "pe": 10.0}, **k)


def test_best_on_all_three_scores_highest_and_parts_average():
    out = R.score([_r("1101", mom=-.1, net5=-5, pb=9, pe=40.0), _r("1102"), _r("1103", mom=.2, net5=9, pb=.5, pe=5.0)])
    assert [r["code"] for r in out] == ["1103", "1102", "1101"]
    assert all(abs(r["rec"] - (r["t"] + r["c"] + r["v"]) / 3) < 1e-9 for r in out)


def test_losers_penny_and_missing_are_excluded():
    bad = [_r("1", pe=None), _r("2", pe=-3.0), _r("3", px=10.0), _r("4", mom=None), _r("5", vol=0)]
    assert [r["code"] for r in R.score(bad + [_r("6")])] == ["6"] and R.score(bad) == []


def test_pool_is_200_largest_by_amount_and_industry_cap():
    rows = [_r("%04d" % i, vol=1000 + i, mom=i / 1000, ind="A" if i > 240 else "B%d" % i) for i in range(1, 251)]
    s = R.score(rows)
    assert len(s) == 200 and min(r["code"] for r in s) == "0051"
    t = R.top(s)
    assert len(t) == 10 and sum(r["ind"] == "A" for r in t) == 3


def test_log_never_rewrites_a_day(tmp_path, monkeypatch):
    monkeypatch.setattr(stock, "REC_LOG", str(tmp_path / "l.json"))
    stock.log_picks([{"code": "2330", "rec": 80.4}], "20261222")
    assert stock.log_picks([{"code": "2317", "rec": 70}], "20261222") == {"20261222": [["2330", 80]]}


def test_card_escapes_and_has_check_button():
    h = stock.rec_card(R.top(R.score([_r("1101", name="<b>x")])), lambda s: s.replace("<", "&lt;"))
    assert "&lt;b>x" in h and 'data-chk="1101"' in h


def test_outsiders_use_same_ruler_and_do_not_change_the_pool():
    base = [_r("%04d" % i, mom=i / 100, net5=i, pb=i, pe=float(i)) for i in range(1, 21)]
    alone = {r["code"]: r["rec"] for r in R.score(base)}
    out = {r["code"]: r for r in R.grade(base + [_r("9001", px=5.0, mom=9.0, net5=999, pb=.1, pe=-3.0), _r("9002", pb=None)])}
    assert {c: out[c]["rec"] for c in alone} == alone
    assert not out["9001"]["pool"] and out["9001"]["t"] == 100 and out["9001"]["v"] < 100 and "9002" not in out
