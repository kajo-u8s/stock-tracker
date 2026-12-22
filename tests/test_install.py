"""安裝按鈕：只在首頁、冪等、在建議卡片與溫度計之間。"""
import patch_site as ps

PAGE = ('<html><head></head><body><nav class="tabbar"></nav><div class="card" id="advice"></div>'
        + ps.INSTALL_ANCHOR + '</body></html>')


def test_home_only_and_idempotent():
    once, changed = ps.patch_install(PAGE, "index.html")
    assert changed and once.count('id="install"') == 1 and once.count('id="bip"') == 1
    assert once.index('id="advice"') < once.index('id="install"') < once.index(ps.INSTALL_ANCHOR)
    assert ps.patch_install(once, "index.html") == (once, False)
    other, _ = ps.patch_install(PAGE, "stocks.html")
    assert 'id="install"' not in other and 'id="bip"' in other


def test_real_home_has_install_card():
    """引擎改過區塊標題後，按鈕曾經整個消失而沒有人發現。"""
    import pathlib
    home = pathlib.Path(ps.__file__).resolve().parent.parent / "index.html"
    assert 'id="install"' in home.read_text(encoding="utf-8")
