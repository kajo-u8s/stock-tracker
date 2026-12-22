"""ETF 頁讀首頁 DASH 的今日建議；讀不到要退回定額照扣。"""
import gen_stock_pages as g


def test_read_advice_present():
    html = ('<script>const DASH={"composite": 58.9, "band": "x", "advice": {"action": "定額照扣，有閒錢可以多買一些", '
            '"why": "觸發", "rule": "deep_dd", "mult": 2.0}, "score_history": []};</script>')
    a = g.read_advice(html)
    assert a["mult"] == 2.0 and "多買" in a["action"]


def test_read_advice_missing_defaults():
    assert g.read_advice('<script>const DASH={"composite": 40};</script>') == {"action": "定額照扣", "mult": 1.0}
    assert g.read_advice('"advice": null') == {"action": "定額照扣", "mult": 1.0}
    assert g.read_advice("") == {"action": "定額照扣", "mult": 1.0}


def test_news_page_has_no_podcast():
    import patch_site as P
    h = ('<h1>消息</h1><h2>股癌</h2><div id="gooaye" class="box"><div><b>EP1</b></div><div class="muted">x</div></div><h2>新聞標題</h2>')
    assert P.patch_news(h, "news.html")[0] == "<h1>消息</h1><h2>新聞標題</h2>"
    a = '<a href="https://player.soundon.fm/p/1" target="_blank" class="box" style="x">最新一集<span>y</span></a><h2>新聞標題</h2>'
    assert P.patch_news(a, "news.html")[0] == "<h2>新聞標題</h2>"
