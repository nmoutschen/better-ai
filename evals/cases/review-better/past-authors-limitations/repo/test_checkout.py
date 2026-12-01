from checkout import checkout_total


def test_no_voucher():
    assert checkout_total(100) == 121.0
