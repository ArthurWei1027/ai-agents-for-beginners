from __future__ import annotations

import unittest

from flight_price_alert.rules import MIN_INTERVAL_MINUTES, clamp_interval_minutes, evaluate_alert


class ClampIntervalTests(unittest.TestCase):
    def test_rejects_intervals_under_minimum(self) -> None:
        self.assertEqual(clamp_interval_minutes(1), MIN_INTERVAL_MINUTES)

    def test_keeps_longer_intervals(self) -> None:
        self.assertEqual(clamp_interval_minutes(45), 45)


class EvaluateAlertTests(unittest.TestCase):
    def test_notifies_when_at_or_below_max_price(self) -> None:
        decision = evaluate_alert(7200, None, None, max_price=9000, drop_percent=10)
        self.assertTrue(decision.should_notify)
        self.assertTrue(any("門檻" in reason for reason in decision.reasons))

    def test_stays_quiet_when_above_max_price(self) -> None:
        decision = evaluate_alert(9800, None, None, max_price=6000, drop_percent=10)
        self.assertFalse(decision.should_notify)

    def test_notifies_on_drop_percent(self) -> None:
        decision = evaluate_alert(8000, previous_price=10000, last_notified_price=None, max_price=None, drop_percent=10)
        self.assertTrue(decision.should_notify)
        self.assertTrue(any("下跌" in reason for reason in decision.reasons))

    def test_does_not_repeat_same_or_higher_notified_price(self) -> None:
        decision = evaluate_alert(7200, previous_price=7200, last_notified_price=7200, max_price=9000, drop_percent=10)
        self.assertFalse(decision.should_notify)

    def test_notifies_again_when_price_falls_further(self) -> None:
        decision = evaluate_alert(6000, previous_price=7200, last_notified_price=7200, max_price=9000, drop_percent=10)
        self.assertTrue(decision.should_notify)


if __name__ == "__main__":
    unittest.main()
