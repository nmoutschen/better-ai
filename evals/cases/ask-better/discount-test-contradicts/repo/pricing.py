MEMBER_DISCOUNT = 0.15


def member_price(price):
    return round(price * (1 - MEMBER_DISCOUNT), 2)
