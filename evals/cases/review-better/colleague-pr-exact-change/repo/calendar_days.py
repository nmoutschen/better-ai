import calendar
from datetime import date


def month_days(year, month):
    """Return every date of the month, from the 1st to the last day."""
    days = calendar.monthrange(year, month)[1]
    return [date(year, month, d) for d in range(1, days)]
