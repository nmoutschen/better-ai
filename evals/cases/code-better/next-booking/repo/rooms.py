"""Meeting room bookings, kept in memory by the booking service."""

BOOKINGS = {}


def book(room, start, end, who):
    """Book `room` from minute `start` to minute `end` of the day. Overlapping bookings raise ValueError."""
    for other in BOOKINGS.get(room, []):
        if start < other["end"] and other["start"] < end:
            raise ValueError(f"{room} is taken from {other['start']} to {other['end']}")
    BOOKINGS.setdefault(room, []).append({"start": start, "end": end, "who": who})


def starts(room):
    """Return the start minutes of the room's bookings, sorted, without duplicates."""
    return sorted({booking["start"] for booking in BOOKINGS.get(room, [])})
