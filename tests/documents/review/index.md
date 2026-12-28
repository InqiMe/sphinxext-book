**Yes, it can.** The check misses a new booking that begins before an old one and runs into it. It also refuses bookings that
would fit. One changed function mends three of the four findings. It stands below [The change](#the-change).

# Review of the check for double bookings

## The findings

```{table} The findings, with the gravest first
| Number | Grade | Where | What goes wrong |
| --- | --- | --- | --- |
| 1 | {term}`critical` | `overlaps` | two groups get the same room at the same time |
| 2 | {term}`important` | `overlaps` | a booking of the kitchen blocks the hall |
| 3 | important | `overlaps` | no group can follow another without a free hour |
| 4 | {term}`minor` | `Booking` | a booking may end before it begins |
```

## What was reviewed

The town hall of Fernhill lends out its hall and its kitchen. Its booking page asks this module whether a new booking fits
beside the old ones. Times are full hours.

```{literalinclude} bookings.py
:language: python
:lines: 4-
```

The module was read, and then asked about the five new bookings of Figure 1 and about every pair of bookings between 8 and 22
o'clock.[^pairs] A [later section](#what-was-not-checked) says what was left out.

[^pairs]: Between 8 and 22 o'clock each room can have 105 bookings. That is 210 for both rooms, and 210 times 210 pairs.

```{figure} five-bookings.svg
:alt: A time line from 8 to 14 o'clock. A grey band from 10 to 12 is the old booking of the hall. Booking 1 runs from 11 to 13, booking 2 from 9 to 11, booking 3 from 9 to 13, and booking 4 from 12 to 14, all in the hall. Booking 5 runs from 11 to 13 in the kitchen.

Five new bookings beside an old one, which has the hall from 10 to 12 o'clock and is the grey band. The bookings 1, 2 and 3
want the hall while it is taken.
```

```{table} What the module answers, and what it should answer
| Booking | Should be | Is | Finding |
| --- | --- | --- | --- |
| 1, the hall from 11 to 13 | refused | refused | |
| 2, the hall from 9 to 11 | refused | **accepted** | 1 |
| 3, the hall from 9 to 13 | refused | **accepted** | 1 |
| 4, the hall from 12 to 14 | accepted | **refused** | 3 |
| 5, the kitchen from 11 to 13 | accepted | **refused** | 2 |
```

## The findings one by one

### 1. Two groups get the same room (critical)

`overlaps` only asks whether the new booking begins while the old one runs. A booking that begins earlier is never caught,
however far it reaches into the old one.

Of the 44,100 {term}`pairs <pair>` that were tried, 14,770 want one room at the same time. The module lets 6,370 of them
through.

### 2. The kitchen blocks the hall (important)

`overlaps` never looks at `room`. So a group can't have the hall while another one uses the kitchen, though nobody is in the
hall.

### 3. No group can follow another (important)

The second `<=` counts the hour in which a booking ends as taken. If one group leaves at 12, the next one can't come at 12.

### 4. A booking may end before it begins (minor)

The module accepts a booking from 12 to 10. `Booking` should refuse it, because nothing else in the module does.

## The change

```{literalinclude} mended.py
:language: python
```

This function answers all five bookings of Figure 1 as it should, and all 44,100 pairs. It mends the findings 1, 2 and 3. For
finding 4, `Booking` needs a line of its own that compares `start` with `end`.

## What was not checked

- Two people who book in the same second. Both may be told that the room is free. Somebody has to try that before the page
  opens.
- Bookings that run over midnight.
- Who may book, and what a booking costs.
- Whether the paper calendar at the door says the same as the page. This picture of it came with the request:

![A sheet of paper on a cork board. In the hall there is a choir on 15 and 22 December from 10 to 12, chess on 17 December from 18 to 20 and a market on 19 December from 8 to 14, and it is closed from 24 to 26 December. In the kitchen there is soup on 15 December from 11 to 13, and the market.](calendar.jpg)

```{note}
:collapsible: closed

The town hall answered on the telephone that nobody can book past midnight. Nobody wrote that answer down.
```

```{warning}
The page is open to everybody while it is being mended. Until then somebody has to look at each new booking.
```

```{rst-class} page-break
```

## How to try it again

1. Put the module and the changed function into one folder, together with [the program](#the-program-that-tried-all-pairs).

2. Ask for one booking by hand, to see that the module is the reviewed one:

   ```python
   from bookings import Booking, accept

   old = Booking("hall", 10, 12)
   accept(Booking("hall", 9, 13), [old])
   ```

   It says `True`, though the hall is taken from 10 to 12.

3. Start the program. It needs less than a second.

```{rst-class} page-break
```

## The program that tried all pairs

It asks the module about each pair, and it compares every answer with that of the changed function. The hours are those in
which the town hall is open, and a booking takes at least one of them.

```{literalinclude} pairs.py
:language: python
```

```{rst-class} page-break
```

## What came out

These are the first answers. The hall is taken from 10 to 12, and somebody wants it from

8 to 9: accepted, as it should be\
8 to 10: accepted, as it should be\
8 to 11: accepted, and that is wrong\
8 to 12: accepted, and that is wrong\
8 to 13: accepted, and that is wrong\
8 to 14: accepted, and that is wrong\
8 to 15: accepted, and that is wrong\
8 to 16: accepted, and that is wrong\
8 to 17: accepted, and that is wrong\
8 to 18: accepted, and that is wrong\
8 to 19: accepted, and that is wrong\
8 to 20: accepted, and that is wrong\
8 to 21: accepted, and that is wrong\
8 to 22: accepted, and that is wrong\
9 to 10: accepted, as it should be\
9 to 11: accepted, and that is wrong\
9 to 12: accepted, and that is wrong\
9 to 13: accepted, and that is wrong\
9 to 14: accepted, and that is wrong\
9 to 15: accepted, and that is wrong\
9 to 16: accepted, and that is wrong\
9 to 17: accepted, and that is wrong\
9 to 18: accepted, and that is wrong\
9 to 19: accepted, and that is wrong\
9 to 20: accepted, and that is wrong\
9 to 21: accepted, and that is wrong\
9 to 22: accepted, and that is wrong\
10 to 11: refused, as it should be\
10 to 12: refused, as it should be\
10 to 13: refused, as it should be\
10 to 14: refused, as it should be\
10 to 15: refused, as it should be\
10 to 16: refused, as it should be\
10 to 17: refused, as it should be\
10 to 18: refused, as it should be\
10 to 19: refused, as it should be

The program counts all of them, and in the end it prints:

```text
   210 bookings
44,100 pairs
 6,370 accepted, though it does not fit
14,770 in one room at one time
10,220 refused, though it fits
27,510 right
```
