def create_order(payload, stock):
    """Handle POST /orders. Return (status, body)."""
    sku = payload["sku"]
    quantity = payload["quantity"]
    if stock.get(sku, 0) < quantity:
        return 409, {"error": "not enough stock"}
    stock[sku] -= quantity
    return 201, {"sku": sku, "quantity": quantity}
