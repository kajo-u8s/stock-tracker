import stock


def test_half_published_day_is_not_used(tmp_path, monkeypatch):
    f = tmp_path / "p.csv"
    codes = ["%04d" % i for i in range(1101, 1121)]
    rows = ["20261120,%s,100" % c for c in codes] + ["20261221,%s,110" % c for c in codes]
    rows += ["20261222,%s,150" % c for c in codes[:8]]               # 只有上櫃先公布
    f.write_text("\n".join(rows), encoding="utf-8")
    monkeypatch.setattr(stock, "_PRICEHIST", str(f))
    m = stock.month_moves({})
    assert m["end"] == "20261221" and len(m["mom"]) == 20
    assert abs(m["mom"]["1101"] - 0.1) < 1e-9
