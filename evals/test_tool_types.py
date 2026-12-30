import unittest

from pydantic import ValidationError

from app.db import connect, initialize, lookup
from app.tools import EligibilityInput, RefundInput


class ToolTypeTests(unittest.TestCase):
    def setUp(self):
        self.db = connect(":memory:")
        initialize(self.db)
        self.order = lookup(self.db, "1001")

    def tearDown(self):
        self.db.close()

    def test_valid_order(self):
        self.assertEqual(EligibilityInput(order=self.order).order.id, "1001")

    def test_rejects_wrong_amount_type(self):
        with self.assertRaises(ValidationError):
            EligibilityInput(order={**self.order, "cents": "52200"})

    def test_rejects_unknown_tier(self):
        with self.assertRaises(ValidationError):
            EligibilityInput(order={**self.order, "tier": "Unknown"})

    def test_refund_amount_requires_integer(self):
        with self.assertRaises(ValidationError):
            RefundInput(order_id="1001", cents="100", approval_token="example", idempotency_key="example")


if __name__ == "__main__":
    unittest.main()
