import config
import stock


def _render(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "OUTPUT_DIR", str(tmp_path))
    uni = [{"code": "2330", "name": "台積電", "score": 60.0, "env": 59, "chips": 50, "val": 40}]
    stock.render_stocks_page([], [], uni)
    return ((tmp_path / "stocks.html").read_text(encoding="utf-8"),
            (tmp_path / "watch.html").read_text(encoding="utf-8"))


def test_search_and_watchlist_live_only_on_watch_page(tmp_path, monkeypatch):
    stocks, watch = _render(tmp_path, monkeypatch)
    for el in ('id="q"', 'id="res"', 'id="wl"'):
        assert el in watch and el not in stocks
    assert 'data-mode=\"stk\"' in stocks


def test_watch_page_never_focuses_input(tmp_path, monkeypatch):
    _, watch = _render(tmp_path, monkeypatch)
    assert "autofocus" not in watch and ".focus(" not in watch
