# The interface

Everything that the package has is in this chapter. [Your first reading](first-reading.md) shows most of it at work.

```{py:module} garden
```

```{py:class} Station(port, threshold=25.0)
A box at a serial port.

:param port: The name of the port.
:param threshold: The least water in the soil, in per cent.
:raises OSError: Nothing answers at the port.
```

```{py:method} Station.read()
Wait for the next samples and return them as a reading.

:returns: The reading, with the attributes `air`, `rain` and `soil`.
```

```{py:function} dry(readings, threshold=25.0)
Return the hours in which the soil was drier than the threshold.

:param readings: The readings of a log, in the order of their time.
:returns: The number of hours.
```
