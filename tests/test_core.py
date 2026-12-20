# -*- coding: utf-8 -*-
import unittest

from lhb_gap_relay.monitor import calc_limits, evaluate_auction_candidate
from lhb_gap_relay.screener import (
    classify_board_form,
    count_consecutive_limit_ups,
    is_break_new_high,
    is_mainboard_clean,
)


class TestCoreLogic(unittest.TestCase):
    def test_is_mainboard_clean(self):
        self.assertTrue(is_mainboard_clean("000001", "平安银行"))
        self.assertTrue(is_mainboard_clean("600519", "贵州茅台"))
        self.assertFalse(is_mainboard_clean("300750", "宁德时代"))
        self.assertFalse(is_mainboard_clean("688981", "中芯国际"))
        self.assertFalse(is_mainboard_clean("000002", "*ST万科"))
        self.assertFalse(is_mainboard_clean("600001", "退市示例"))

    def test_count_consecutive_limit_ups(self):
        bars = [
            {"date": "20261215", "pre_close": 9.0, "close": 9.5},
            {"date": "20261216", "pre_close": 9.5, "close": 10.45},
            {"date": "20261217", "pre_close": 10.45, "close": 11.50},
        ]
        self.assertEqual(count_consecutive_limit_ups(bars), 2)

    def test_classify_board_form(self):
        self.assertEqual(classify_board_form({"open": 11.0, "low": 11.0}, 11.0), (True, False))
        self.assertEqual(classify_board_form({"open": 11.0, "low": 10.5}, 11.0), (False, True))
        self.assertEqual(classify_board_form({"open": 10.2, "low": 10.1}, 11.0), (False, False))

    def test_is_break_new_high(self):
        qfq = [{"date": f"202601{i:02d}", "high": 10.0, "close": 9.5} for i in range(1, 10)]
        qfq.append({"date": "20260110", "high": 10.5, "close": 10.45})
        self.assertTrue(is_break_new_high(qfq, "20260110", boards=1, window=250))

        qfq[-1] = {"date": "20260110", "high": 9.8, "close": 9.7}
        self.assertFalse(is_break_new_high(qfq, "20260110", boards=1, window=250))

    def test_evaluate_auction_candidate(self):
        meta = {
            "code": "000001",
            "name": "示例股",
            "prev_close": 10.0,
            "yesterday_high_limit": 10.0,
            "today_high_limit": 11.0,
            "float_share": 100_000_000.0,
        }
        fl = {"min_open_gap_pct": 4.0, "min_call_turnover_pct": 1.0, "min_call_amt_wan": 3000.0}
        q_ok = {
            "name": "示例股",
            "pre_close": 10.0,
            "open": 10.5,
            "price": 10.5,
            "vol_hands": 35000.0,  # 3.5% turnover
            "amt_wan": 3675.0,
            "bid1": 10.5,
            "bid1_v": 0.0,
            "ask1": 10.5,
            "ts": "20261218092505",
        }
        res = evaluate_auction_candidate(meta, q_ok, fl, is_final=True, today_str="20261218", check_today=True)
        self.assertTrue(res["qualified"])

        q_stale = dict(q_ok, ts="20261217150000")
        res_stale = evaluate_auction_candidate(meta, q_stale, fl, is_final=True, today_str="20261218", check_today=True)
        self.assertFalse(res_stale["qualified"])

    def test_calc_limits(self):
        self.assertEqual(calc_limits("000001", "示例", 10.0), (11.0, 9.0))
        self.assertEqual(calc_limits("300750", "创业板", 10.0), (12.0, 8.0))
        self.assertEqual(calc_limits("600001", "*ST示例", 10.0), (10.5, 9.5))


if __name__ == "__main__":
    unittest.main()
