from payouts import payout_cents


def test_fee():
    assert payout_cents(10000) == 9500
