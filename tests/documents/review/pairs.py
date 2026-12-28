"""Ask the module about every pair of bookings of a day."""

from collections import Counter
from itertools import product

from bookings import Booking, accept
from mended import overlaps

OPENS, CLOSES = 8, 22
ROOMS = "hall", "kitchen"


def every_booking():
    """Return each booking that fits between the two hours."""
    return [
        Booking(room, start, end)
        for room in ROOMS
        for start in range(OPENS, CLOSES)
        for end in range(start + 1, CLOSES + 1)
    ]


def verdict(old, new):
    """Say what the module does with a new booking."""
    refused = not accept(new, [old])
    if refused == overlaps(old, new):
        return "right"
    if refused:
        return "refused, though it fits"
    return "accepted, though it does not fit"


def count_verdicts(bookings):
    """Count what the module does with all the pairs."""
    counts = Counter()
    for old, new in product(bookings, repeat=2):
        counts[verdict(old, new)] += 1
        counts["in one room at one time"] += overlaps(old, new)
    return counts


def main():
    bookings = every_booking()
    counts = count_verdicts(bookings)
    print(f"{len(bookings):6,} bookings")
    print(f"{len(bookings) ** 2:6,} pairs")
    for name, count in sorted(counts.items()):
        print(f"{count:6,} {name}")


if __name__ == "__main__":
    main()
