"""All sources, in the order they are read."""
from .sources import inside, outside, trips

SOURCES = [*inside.SOURCES, *outside.SOURCES, *trips.SOURCES]
BY_NAME = {s.name: s for s in SOURCES}
