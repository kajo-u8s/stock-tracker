import news


def test_years_prices_and_points_are_not_stock_codes():
    valid = {"2027": "大成鋼", "2330": "台積電", "6285": "啟碁", "2145": "x"}
    assert news._tag("2027年的台積電，該怎麼看", {}, valid) == []
    assert news._tag("台積電收2145元", {}, valid) == []
    assert news._tag("鎖定【6285 啟碁】", {}, valid) == [("6285", "啟碁")]
