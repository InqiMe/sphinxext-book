# Quick reference

## The marks

| Mark | Meaning | What to do |
| --- | --- | --- |
| `f` | frost | wait for warmer weather |
| `s` | a sensor doesn't answer | look at its cable |
| `b` | the battery is nearly empty | put in two new cells |

## The calls

```python
from garden import Station, dry

station = Station("/dev/ttyUSB0", threshold=30.0)
readings = [station.read() for _ in range(144)]
print(dry(readings), "dry hours today")
```
