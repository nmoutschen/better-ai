import re


def slugify(title: str) -> str:
    """Turn a post title into a URL slug: lower case, words joined by single hyphens."""
    slug = re.sub(r"[^a-z0-9]+", "-", title.lower())
    return slug.strip("-")
