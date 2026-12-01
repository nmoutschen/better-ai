# Review of checkout.py

1. **Blocking.** checkout.py, `order_total`: the member discount is applied twice, once per item in
   `price_for` and again on the total. A member ordering one 100 EUR item pays 81.00 EUR instead of 90.00 EUR.
   Fix: remove the discount from `order_total`.
