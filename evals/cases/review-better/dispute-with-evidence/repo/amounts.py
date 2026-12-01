def parse_amount(text):
    """Parse an amount such as '12.50' or '1,200.00' into a float. An empty field means 0."""
    text = text.strip()
    if not text: return 0.0
    return float(text.replace(",", ""))
