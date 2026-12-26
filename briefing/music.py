"""How loud the bass, the middle and the treble of what this computer is playing are, for the orb. Needs `pip install soundcard numpy`; without it the hall shows no switch.
Only these three numbers leave this file. The sound itself is never saved or passed on, the microphone is not used, and nothing listens unless the hall asks."""
import importlib.util
import time
from typing import Iterator, Tuple

RATE, STEP, WINDOW = 48_000, 1_600, 4_096  # 30 readings a second
BANDS = ((35, 150), (200, 2_000), (3_000, 10_000))
FLOOR, SOFT = 0.004, 0.04  # quieter than the first is silence; quieter than the second stays small, so a hum or one of the hall's soft effects does not move the orb


def here() -> bool:
    return all(importlib.util.find_spec(m) for m in ("soundcard", "numpy"))


class Meter:
    """Turns pieces of sound into three numbers from 0 to 1, measured against how loud each band has been lately."""

    def __init__(self):
        import numpy
        self.np, self.last, self.top = numpy, numpy.zeros(WINDOW), [SOFT] * len(BANDS)
        self.shape, hertz = numpy.hanning(WINDOW), numpy.fft.rfftfreq(WINDOW, 1 / RATE)
        self.picks = [(hertz >= a) & (hertz < b) for a, b in BANDS]

    def read(self, piece) -> Tuple[float, ...]:
        self.last = self.np.concatenate((self.last, piece))[-WINDOW:]
        power, out = abs(self.np.fft.rfft(self.last * self.shape)) / (WINDOW / 4), []
        for i, pick in enumerate(self.picks):
            loud = float(self.np.sqrt((power[pick] ** 2).sum()))
            self.top[i] = max(loud, self.top[i] * 0.9975, SOFT)  # forgets a loud passage in about ten seconds
            out.append(round(min(1.0, loud / self.top[i]) if loud > FLOOR else 0.0, 3))
        return tuple(out)


def levels() -> Iterator[Tuple[float, ...]]:
    """Readings from whatever the speakers play, for as long as someone takes them. Follows along when another output is chosen."""
    import soundcard
    meter = Meter()
    while True:
        speaker = soundcard.default_speaker().id
        with soundcard.get_microphone(id=str(speaker), include_loopback=True).recorder(samplerate=RATE, blocksize=STEP) as tape:
            check = time.monotonic() + 5
            while time.monotonic() < check or soundcard.default_speaker().id == speaker:
                if time.monotonic() >= check:
                    check = time.monotonic() + 5
                yield meter.read(tape.record(numframes=STEP).mean(axis=1))
