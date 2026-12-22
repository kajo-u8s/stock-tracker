import me


def test_page_is_private_and_self_contained():
    h = me.page({"action": "定額照扣，別停", "why": '跌 "很多"'})
    assert 'name="robots" content="noindex"' in h and 'rel="manifest"' not in h
    assert "&quot;別停" not in h and "定額照扣，別停" in h
    assert 'http-equiv="refresh"' not in h           # 填到一半不能被重新整理
