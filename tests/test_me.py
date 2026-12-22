import pytest

import me


def test_page_is_private_and_self_contained():
    h = me.page({"dd": -0.23, "peak": "2026-10-06"})
    assert 'name="robots" content="noindex"' in h and 'rel="manifest"' not in h
    assert "&quot;dd&quot;: -0.23" in h
    assert 'http-equiv="refresh"' not in h           # 填到一半不能被重新整理


def test_market_drawdown_and_peak():
    day = 86400
    px = [100.0] * 300
    px[290], px[-1] = 200.0, 150.0
    m = me.market({"twii": {"timestamps": [day * (20000 + i) for i in range(300)], "close": px}})
    assert m["dd"] == -0.25
    assert m["peak"] == me.dt.datetime.fromtimestamp(day * 20290, me.dt.timezone.utc).date().isoformat()
    with pytest.raises(ValueError):
        me.market({})
