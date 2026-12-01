def parse_tags(text):
    """Split a comma-separated tag string into clean, lower-case tags. Return None when there are none."""
    if not text.strip():
        return None
    return [t.strip().lower() for t in text.split(",") if t.strip()]
