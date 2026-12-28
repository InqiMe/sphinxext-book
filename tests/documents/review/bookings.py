from dataclasses import dataclass


@dataclass
class Booking:
    room: str
    start: int
    end: int


def overlaps(first, second):
    return first.start <= second.start <= first.end


def accept(new, bookings):
    return not any(overlaps(old, new) for old in bookings)
