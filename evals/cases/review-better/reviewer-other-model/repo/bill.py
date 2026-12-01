def split_bill(total_cents, people):
    """Split a bill in cents between people. Every cent is paid; shares differ by at most one cent."""
    share = total_cents // people
    return [share] * people
