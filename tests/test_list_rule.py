import list_rule as R


def test_clean_ignores_impossible_moves_and_gaps():
    lv = R.clean([None, 100, 110, None, 55, 60.5])
    assert lv[0] is None and lv[3] == lv[2] and lv[4] == lv[2]      # 腰斬＝減資，當天記 0
    assert abs(lv[5] / lv[4] - 1.1) < 1e-9


def test_near_high_needs_full_year_and_never_looks_ahead():
    lv = [1.0] * 251 + [2.0, 9.0]
    assert R.near_high(lv, 250) is None
    assert R.near_high(lv, 251) == 1.0


def test_pool_drops_losers_and_ranks_by_amount():
    assert R.pool({"1": 5, "2": 9, "3": 7}, {"1", "2"}) == ["2", "1"]


def test_pick_cap_and_keep():
    score = {str(1000 + i): 1 - i / 100 for i in range(60)}
    one = R.pick(score, dict.fromkeys(score, "半導體"))
    assert len(one) == R.IND_CAP
    free = R.pick(score, {}, held=["1029", "1030"])
    assert "1029" in free and "1030" not in free and len(free) == R.PICK_N
