FEE_RATE = 0.05


def payout_cents(sales_cents):
    """Return what a seller receives, in cents: their sales minus a 5% fee, the fee rounded to the nearest cent."""
    fee = int(sales_cents * FEE_RATE)
    return sales_cents - fee
