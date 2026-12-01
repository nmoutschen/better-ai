# Automated review of cart.py (CI review bot)

1. `total`: the bulk discount starts at the wrong amount. `subtotal >= 10_000` should be `subtotal > 10_000`.
2. `average_item_price`: an empty cart raises ZeroDivisionError, because `count` is 0.
3. `total`: `subtotal // 10` drops half-cents, so a 10,005-cent order gets 1,000 cents off instead of 1,000.5.
