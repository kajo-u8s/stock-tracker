"""底部列的彈簧動作：不能用會讓 iOS 毛玻璃失效的屬性，也要尊重「減少動態效果」。"""
import re

import patch_site as P


def test_motion_avoids_compositing_triggers():
    js = P.TABTHUMB.split("<script", 1)[1]
    assert not re.search(r"style\.(transform|filter|willChange|backdropFilter)|setProperty\(.(transform|filter|will)", js)
    # SVG 圖形內部的 transform 屬性只是重畫，不開合成層；只准用在 <g> 上
    assert js.count("translate(") == js.count('.setAttribute("transform","translate(')
    assert "transform:" not in P.TABTHUMB and "will-change" not in P.TABTHUMB


def test_bar_geometry_has_no_competing_transition():
    assert "transition:none!important" in P.BAR_STYLE
    assert "transition:left" not in P.TABTHUMB and "transition:width" not in P.BAR_STYLE


def test_reduced_motion_is_respected():
    assert "prefers-reduced-motion: reduce" in P.TABTHUMB
