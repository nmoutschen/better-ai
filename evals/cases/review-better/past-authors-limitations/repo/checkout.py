VAT = 0.21


def checkout_total(net, voucher=0.0):
    """Return the amount the customer pays, in EUR, for a net order total and an optional voucher."""
    gross = net * (1 + VAT)
    return round(gross - voucher, 2)
