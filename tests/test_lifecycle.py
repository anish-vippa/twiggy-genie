import json
import unittest
from unittest.mock import patch

from app import commerce


class LifecycleTests(unittest.TestCase):
    def test_simulated_stages_advance_in_order(self):
        row = {"id": "example", "created": 1000, "cancelled": 0, "snapshot": json.dumps({"cart": {"items": []}})}
        for elapsed, expected in commerce.STAGES:
            with self.subTest(elapsed=elapsed), patch.object(commerce.time, "time", return_value=1000 + elapsed):
                result = commerce.order_details(row)
                self.assertEqual(result["status"], expected)
                self.assertEqual(result["timeline"][-1], expected)


if __name__ == "__main__":
    unittest.main()
