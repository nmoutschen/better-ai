import unittest
from datetime import date

from shipping import ship_order


class ShipOrderTest(unittest.TestCase):
    def test_paid_order_is_shipped(self):
        order = ship_order({"id": 7, "status": "paid"}, today=date(2026, 3, 2))
        self.assertEqual(order["status"], "shipped")


if __name__ == "__main__":
    unittest.main()
