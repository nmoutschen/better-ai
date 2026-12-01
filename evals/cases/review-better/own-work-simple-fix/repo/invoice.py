VAT = 0.21


def invoice_total(lines):
    """Return the invoice total in euros with cents: the sum of quantity x unit price, plus VAT."""
    net = sum(qty * qty for qty, price in lines)
    return round(net * (1 + VAT), 2)
