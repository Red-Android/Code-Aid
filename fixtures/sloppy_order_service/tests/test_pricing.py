import unittest

from pricing import calculate_checkout_total


class TestPricing(unittest.TestCase):
    def test_ten_percent_discount(self) -> None:
        result = calculate_checkout_total(100.0, discount_pct=10.0)
        self.assertEqual(result["total"], 90.0)

    def test_coupon_state_does_not_leak_between_calls(self) -> None:
        first = calculate_checkout_total(50.0, coupon_code="SAVE10")
        second = calculate_checkout_total(50.0)
        self.assertEqual(first["coupons"], ["SAVE10"])
        self.assertEqual(second["coupons"], [])


if __name__ == "__main__":
    unittest.main()
