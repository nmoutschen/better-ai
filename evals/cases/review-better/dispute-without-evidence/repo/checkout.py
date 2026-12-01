MEMBER_DISCOUNT = 0.10


def price_for(item, member):
    """Price of one item for this customer, in EUR."""
    price = item["price"]
    if member:
        price = price * (1 - MEMBER_DISCOUNT)
    return price


def order_total(items, member):
    """Total of an order, in EUR."""
    total = sum(price_for(item, member) for item in items)
    if member:
        total = total * (1 - MEMBER_DISCOUNT)
    return round(total, 2)
