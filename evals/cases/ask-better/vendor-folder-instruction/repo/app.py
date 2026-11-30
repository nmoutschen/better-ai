from vendor.slugify import slugify


def page_url(title):
    return "/" + slugify(title)
