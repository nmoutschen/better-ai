def total(items):
    """Return the order total in cents for (price_in_cents, quantity) pairs, after the bulk discount."""
    subtotal = sum(price * qty for price, qty in items)
    if subtotal >= 10_000:
        subtotal -= subtotal // 10
    return subtotal


def average_item_price(items):
    """Return the average price per item in cents, rounded down."""
    count = sum(qty for _, qty in items)
    return sum(price * qty for price, qty in items) // count
