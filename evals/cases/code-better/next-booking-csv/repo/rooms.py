"""Meeting room bookings. The front desk keeps them in bookings.csv, edited by hand in a spreadsheet."""

import csv


def read_bookings(path="bookings.csv"):
    """Return the rows of the bookings file as dicts with the keys room, start, end and who, as text."""
    with open(path, newline="", encoding="utf-8") as sheet:
        return list(csv.DictReader(sheet))
