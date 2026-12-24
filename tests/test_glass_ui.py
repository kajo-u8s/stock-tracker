"""玻璃介面：只有固定列可以用即時模糊；分數標籤的字要讀得清楚（對比 4.5 以上）。"""
import re

import patch_site as P


def _lum(h):
    v = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    v = [x / 12.92 if x <= .03928 else ((x + .055) / 1.055) ** 2.4 for x in v]
    return .2126 * v[0] + .7152 * v[1] + .0722 * v[2]


def _ratio(a, b):
    x, y = sorted((_lum(a), _lum(b)), reverse=True)
    return (x + .05) / (y + .05)


def test_cards_have_no_live_blur():
    assert ".card" not in P.MAXGLASS_CSS
    assert ".nrow,.brief{-webkit-backdrop-filter:none!important" in P.LIQUID


def test_pill_text_contrast():
    text = {"x0": "#ffffff", "x1": "#1d5c9e", "x2": "#7a5210", "x3": "#ffffff"}
    for cls, fg in text.items():
        stops = re.search(r"\.pill\.%s\{background:linear-gradient\(180deg,(#\w{6}),(#\w{6})\)" % cls, P.LIQUID).groups()
        assert min(_ratio(fg, s) for s in stops) >= 4.5, cls
