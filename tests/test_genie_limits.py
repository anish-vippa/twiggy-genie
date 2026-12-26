import unittest

from app.genie import daily_quota_exhausted, explicit_limits, failure_kind


class LimitTests(unittest.TestCase):
    def test_currency_and_listed_exclusions(self):
        self.assertEqual(explicit_limits("dessert under ₹150 without dairy"),
                         {"max_price": 150, "exclude": ["dairy"]})

    def test_delivery_time_is_not_a_price(self):
        self.assertNotIn("max_price", explicit_limits("within 30 minutes"))

    def test_telugu_budget(self):
        self.assertEqual(explicit_limits("Anna 300 lopala manchi food"), {"max_price": 300})

    def test_spice_and_delivery_limits(self):
        self.assertEqual(explicit_limits("spicy food that arrives in 30 minutes"),
                         {"min_spice": 3, "max_eta": 30})
        self.assertEqual(explicit_limits("mild food"), {"max_spice": 2})

    def test_daily_quota_is_reported_separately(self):
        error = RuntimeError()
        error.details = {"error": {"details": [{"violations": [{"quotaId": "RequestsPerDayPerModel"}]}]}}
        self.assertTrue(daily_quota_exhausted(error))
        self.assertEqual(failure_kind(error), "daily_quota_exhausted")


if __name__ == "__main__":
    unittest.main()
