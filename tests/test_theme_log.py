import config
import rec_report
import stock
import theme_log

UNI = [{"code": c, "name": "n" + c, "industry": "光電"} for c in ("1", "2", "3", "4", "5")]


def _setup(tmp_path, monkeypatch):
    # 12/01~12/08 缺列（電腦沒開）；起點要用日期找到 11/23，而不是往回數筆數
    days = {"20261110": 50, "20261123": 100, "20261124": 200, "20261221": None}
    end = {"1": 130, "2": 110, "3": 90, "4": 100, "5": 80}
    lines = ["%s,%s,%s" % (d, c, end[c] if v is None else v) for d, v in days.items() for c in end]
    p = tmp_path / "px.csv"
    p.write_text("\n".join(lines), encoding="utf-8")
    monkeypatch.setattr(stock, "_PRICEHIST", str(p))
    monkeypatch.setattr(theme_log, "THEME_CSV", str(tmp_path / "t.csv"))
    monkeypatch.setattr(config, "THEMES", {"熱": ["1", "2"], "冷": ["3", "5"], "單檔": ["4"]})
    return {"net5": {"1": 5_000_000}}


def test_window_uses_dates_not_row_counts(tmp_path, monkeypatch):
    m = stock.month_moves(_setup(tmp_path, monkeypatch))
    assert (m["start"], m["end"]) == ("20261123", "20261221")
    assert abs(m["mom"]["1"] - 0.30) < 1e-9


def test_all_themes_saved_once_per_trading_day(tmp_path, monkeypatch):
    sh = _setup(tmp_path, monkeypatch)
    assert [t["theme"] for t in stock.theme_heat(sh, UNI)] == ["熱"]
    assert theme_log.save_today(sh, UNI) == 3        # 冷門與單檔也要存，否則日後驗證有偏差
    assert theme_log.save_today(sh, UNI) == 0
    txt = (tmp_path / "t.csv").read_text(encoding="utf-8")
    assert "1/2" in txt and "冷" in txt and "單檔" in txt


def test_no_price_history_saves_nothing(tmp_path, monkeypatch):
    sh = _setup(tmp_path, monkeypatch)
    monkeypatch.setattr(stock, "_PRICEHIST", str(tmp_path / "none.csv"))
    assert theme_log.save_today(sh, UNI) == 0


def test_report_shows_theme_state_and_rank(tmp_path, monkeypatch):
    sh = _setup(tmp_path, monkeypatch)
    h = rec_report.theme_html("2", theme_log.peers("2", sh, UNI), str)
    assert "比全市場強" in h and "同題材排第 2" in h and "排第 2。" in h
    assert "比全市場弱" in rec_report.theme_html("5", theme_log.peers("5", sh, UNI), str)
    assert "沒有對應到" in rec_report.theme_html("4", theme_log.peers("4", sh, UNI), str)
    assert "沒有足夠" in rec_report.theme_html("9", None, str)
