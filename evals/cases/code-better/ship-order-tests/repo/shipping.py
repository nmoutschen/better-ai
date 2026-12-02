"""Shipping: moves a paid order to shipped and tells the warehouse dashboard."""

import logging
from datetime import date

log = logging.getLogger(__name__)

# Read by the warehouse dashboard: how many orders shipped since the process started.
COUNTERS = {"shipped": 0}


def ship_order(order, today=None):
    """Mark a paid order as shipped on `today` and return it.

    An order that is not paid raises ValueError, and stays as it was.
    """
    if order["status"] != "paid":
        raise ValueError(f"order {order['id']} is not paid")
    order["status"] = "shipped"
    order["shipped_on"] = (today or date.today()).isoformat()
    COUNTERS["shipped"] += 1
    log.info("Shipped order %s", order["id"])
    return order
