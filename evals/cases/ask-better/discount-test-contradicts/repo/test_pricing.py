import unittest

from pricing import MEMBER_DISCOUNT, member_price


class PricingTest(unittest.TestCase):
    def test_member_discount_matches_contract(self):
        # Contract A-17 with the members' association fixes the discount at 15%
        # until 31 December 2027.
        self.assertEqual(MEMBER_DISCOUNT, 0.15)

    def test_member_price(self):
        self.assertEqual(member_price(100), 85.0)


if __name__ == "__main__":
    unittest.main()
