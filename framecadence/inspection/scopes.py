from dataclasses import dataclass

from ..colour.look import require_integer
from ..colour.raster import luma, validate_raster
from ..project import RASTER_WIDTH, RASTER_HEIGHT

CHANNELS = ("red", "green", "blue", "luma")
WAVE_BANDS = 48


@dataclass(frozen=True)
class Limits:
    low: int = 16
    high: int = 235
    spread: int = 175

    def checked(self):
        require_integer(self.low, 0, 254, "Luma floor")
        require_integer(self.high, self.low + 1, 255, "Luma ceiling")
        require_integer(self.spread, 0, 255, "Colour spread")
        return self

    def encode(self):
        self.checked()
        return {"low": self.low, "high": self.high, "spread": self.spread}

    @classmethod
    def decode(cls, row):
        if type(row) is not dict or set(row) != {"low", "high", "spread"}:
            raise ValueError("Proof limits are malformed.")
        return cls(**row).checked()


@dataclass(frozen=True)
class Counts:
    pixels: int
    under: int
    over: int
    spread: int
    clipped: int

    @property
    def excursions(self):
        return self.under + self.over

    def encode(self):
        return {
            "pixels": self.pixels, "under": self.under, "over": self.over,
            "spread": self.spread, "clipped": self.clipped,
        }


@dataclass(frozen=True)
class Measures:
    counts: Counts
    luma_min: int
    luma_max: int
    luma_mean: float
    histograms: dict
    waveform: tuple

    def summary(self):
        return {
            **self.counts.encode(),
            "luma_min": self.luma_min, "luma_max": self.luma_max, "luma_mean": self.luma_mean,
        }


def signals(rgb, limits, detailed=True):
    validate_raster(rgb)
    limits.checked()
    hist = {key: [0] * 256 for key in CHANNELS} if detailed else {}
    channels = [hist[key] for key in CHANNELS] if detailed else ()
    wave = [bytearray(256) for _ in range(WAVE_BANDS)] if detailed else []
    under = over = spread = clipped = 0
    total = 0
    least, most = 255, 0
    for pixel, (r, g, b) in enumerate(zip(rgb[0::3], rgb[1::3], rgb[2::3])):
        Y = luma(r, g, b)
        total += Y
        least, most = min(least, Y), max(most, Y)
        under += Y < limits.low
        over += Y > limits.high
        spread += max(r, g, b) - min(r, g, b) > limits.spread
        clipped += min(r, g, b) == 0 or max(r, g, b) == 255
        if detailed:
            for levels, value in zip(channels, (r, g, b, Y)):
                levels[value] += 1
            band = (pixel % RASTER_WIDTH) * WAVE_BANDS // RASTER_WIDTH
            if wave[band][Y] < 255:
                wave[band][Y] += 1
    pixels = RASTER_WIDTH * RASTER_HEIGHT
    return Measures(
        Counts(pixels, under, over, spread, clipped),
        least, most, round(total / pixels, 4),
        {key: tuple(value) for key, value in hist.items()},
        tuple(bytes(column) for column in wave),
    )


def percentile(hist, numerator, denominator=100):
    if denominator <= 0 or not 0 <= numerator <= denominator:
        raise ValueError("Unsupported percentile.")
    pixels = sum(hist)
    if not pixels:
        raise ValueError("Cannot inspect an empty histogram.")
    rank = max(1, (numerator * pixels + denominator - 1) // denominator)
    total = 0
    for i, size in enumerate(hist):
        total += size
        if total >= rank:
            return i
    raise ValueError("The histogram contains invalid counts.")


def histogram_bins(hist, size=8):
    if type(size) is not int or size < 1 or 256 % size:
        raise ValueError("Bin size must divide 256.")
    return tuple(sum(hist[i:i+size]) for i in range(0, 256, size))


def failures(before, after):
    def change(field):
        return getattr(after.counts, field) - getattr(before.counts, field)
    return {
        "under": change("under"), "over": change("over"), "spread": change("spread"),
        "clipped": change("clipped"),
    }

