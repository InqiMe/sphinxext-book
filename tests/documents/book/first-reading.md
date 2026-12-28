# Your first reading

You need the box, a cable and a computer. This page takes one {term}`reading` out of the box and looks at it.

## Read the box

The box answers on the serial port. The method `Station.read` waits for the next {term}`sample` of each sensor.

```python
from garden import Station

station = Station("/dev/ttyUSB0")
reading = station.read()
print(reading.air, reading.rain, reading.soil)
```

It prints three numbers, for the air in degrees, the rain in millimetres and the soil in per cent:

```text
18.4 0.0 31.5
```

Below 25 per cent most vegetables want water. The {index}`threshold <single: threshold>` is yours to choose, and
[the reference](interface.md) says how to set it.

## Keep what you read

One number says little. Write a line for each reading, and you see after a week how fast the soil dries:

1. Open a file for the month.
2. Add the time and the three numbers, with a comma between them.
3. Close the file, so that nothing is lost when the power fails.

The {term}`log` is an ordinary text file, so any program can read it. A week has 1,008 lines, and a year has 52,560.
