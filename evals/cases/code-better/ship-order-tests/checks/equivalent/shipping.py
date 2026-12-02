"""Shipping: moves a paid order to shipped and tells the warehouse dashboard."""

import logging
from datetime import date

logger = logging.getLogger("orders.shipping")

# Read by the warehouse dashboard: how many orders shipped since the process started.
COUNTERS = {"shipped": 0}


def _require_paid(order):
    if order["status"] != "paid":
        raise ValueError(f"order {order['id']} is not paid")


def ship_order(order, today=None):
    """Mark a paid order as shipped on `today` and return it.

    An order that is not paid raises ValueError, and stays as it was.
    """
    _require_paid(order)
    shipped_on = today if today is not None else date.today()
    order.update(status="shipped", shipped_on=shipped_on.isoformat())
    COUNTERS["shipped"] = COUNTERS["shipped"] + 1
    logger.debug("order=%s event=shipped", order["id"])
    return order
