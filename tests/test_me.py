import datetime as dt

import pytest

import me


def test_block_escapes_and_low_card():
    mk = {"dd": -0.2239, "peak": "2026-10-06", "etf": [{"c": "0050", "dd": -0.186}]}
    b = me.block("etf", mk)
    assert 'data-mode="etf"' in b and "&quot;dd&quot;: -0.2239" in b
    c = me.low_card(mk)
    assert "−22.4%" in c and "10 月 6 日" in c and "0050 離高點 <b>−18.6%</b>" in c
    assert "None" not in me.low_card({"dd": 0.0, "peak": "2026-10-06"})


def test_market_drawdown_and_peak():
    day = 86400
    px = [100.0] * 300
    px[290], px[-1] = 200.0, 150.0
    m = me.market({"twii": {"timestamps": [day * (20000 + i) for i in range(300)], "close": px}})
    assert m["dd"] == -0.25
    assert m["peak"] == dt.datetime.fromtimestamp(day * 20290, dt.timezone.utc).date().isoformat()
    with pytest.raises(ValueError):
        me.market({})
