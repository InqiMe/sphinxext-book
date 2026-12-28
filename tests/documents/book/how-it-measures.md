# How the station measures

Three sensors hang on one board. Each of them gives a voltage, and the board turns it into a number. This chapter says
how, and what can go wrong on the way.

## The air

A {term}`thermistor` is a resistor that conducts better the warmer it is. A {term}`shield` keeps the sun off it. The board
sends a small current through it and measures the voltage.

In direct sunlight the sensor would show the warmth of its own case, and that can be ten degrees more than the air. So
hang the box on a north wall, or in the shade of a tree.

## The rain

The rain falls into a funnel, and from there into a {term}`tipping bucket`. When 0.2 mm have come together, the bucket
tips over, empties itself and closes a contact. The board counts the contacts.

In a heavy shower the bucket tips so fast that some rain runs past it. The board adds a {term}`correction` for that. It is
zero for a drizzle, and it reaches eight per cent when 60 mm fall in an hour.

## The soil

Two metal plates stand in the soil, and the soil between them is part of a {term}`capacitor`. Water holds a charge much
better than dry earth does. So the board charges the plates, waits a moment and measures how much has arrived.

```{figure} station.svg
:alt: A drawing of the station from the side. A funnel on top leads to a bucket on a hinge. Below it hangs the board. A cable runs down to two metal plates in the soil.

The station from the side. The funnel feeds the bucket, and the two plates at the bottom stand in the soil.
```

New earth settles for about a week, and the numbers climb while it does. Don't trust them before that.

Salt makes water hold more charge. After you have fertilised, the soil seems wetter than it is, by up to five per cent.
The next rain washes that away.

Frost does the opposite. Ice holds hardly any charge, so frozen soil looks dry. The board says so by a mark behind the
number.

## What the board does with a voltage

The board measures each sensor sixteen times within a second. It leaves out the highest and the lowest four values, and
takes the mean of the rest. That is what you get as one {term}`sample`.

### Why sixteen

One value alone jumps around by half a degree. The mean of eight good ones stays within a tenth, and a second is short
enough that nothing in the garden changes meanwhile.

### Why it leaves some out

A mobile phone beside the box can spoil a value or two. Such a value lies far away from the others, so it is among the
four that go.

### What a mark means

A mark behind a number says that the board doesn't trust it. An `f` stands for frost, an `s` for a sensor that doesn't
answer, and a `b` for a battery that is nearly empty.

### When to change the battery

The battery lasts for about a year. The board begins to write the `b` two weeks before the end, so there is time to buy a
new one. Two cells of the size AA are enough.
