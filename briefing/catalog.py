"""All sources, in the order they are read."""
from .sources import inside, near, outside, trips

SOURCES = [*inside.SOURCES, *near.SOURCES, *outside.SOURCES, *trips.SOURCES]
BY_NAME = {s.name: s for s in SOURCES}
