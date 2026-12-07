from dataclasses import dataclass, asdict
from enum import Enum

from ..colour.look import require_integer
from ..colour.raster import patch_at
from ..project import RASTER_HEIGHT, RASTER_WIDTH
from ..proof.ranges import MAX_PROOF_FRAMES, Span

MAX_PROBES = 12
MAX_PROBE_VALUES = MAX_PROBES * MAX_PROOF_FRAMES


@dataclass(frozen=True)
class Probe:
    name: str
    x: int
    y: int
    radius: int

    def checked(self):
        if not isinstance(self.name, str) or not 1 <= len(self.name.strip()) <= 26:
            raise ValueError("Give each probe a 1 to 26 character label.")
        if any(ord(c) < 32 for c in self.name):
            raise ValueError("Probe labels cannot contain control characters.")
        require_integer(self.x, 0, RASTER_WIDTH - 1, "Probe column")
        require_integer(self.y, 0, RASTER_HEIGHT - 1, "Probe row")
        require_integer(self.radius, 0, 10, "Probe radius")
        return self


class Display(Enum):
    BOTH = "Original and proof"
    CHANGE = "Change only"


@dataclass(frozen=True)
class Reading:
    probe: Probe
    frame: int
    shot: str
    pixels: int
    before_luma: float
    after_luma: float
    before_rgb: tuple
    after_rgb: tuple

    @property
    def change(self):
        return round(self.after_luma - self.before_luma, 2)

    def record(self):
        return dict(asdict(self), delta_luma=self.change)


class Route:
    def __init__(self):
        self.items = ()

    def set(self, items):
        source = tuple(items)
        if len(source) > MAX_PROBES:
            raise ValueError(f"Measure at most {MAX_PROBES} probe points at once.")
        checked = tuple(probe.checked() for probe in source)
        names = [probe.name.strip().casefold() for probe in checked]
        if len(set(names)) != len(names):
            raise ValueError("Probe names must be distinct.")
        self.items = checked

    def add(self, probe):
        self.set((*self.items, probe))

    def replace(self, index, probe):
        if not 0 <= index < len(self.items):
            raise ValueError("Select a probe to replace.")
        self.set((*self.items[:index], probe, *self.items[index+1:]))

    def remove(self, index):
        if not 0 <= index < len(self.items):
            raise ValueError("Select a probe to remove.")
        self.set((*self.items[:index], *self.items[index+1:]))

    def measure(self, inspector, span):
        points = span.points(inspector.project.length, MAX_PROOF_FRAMES)
        if not self.items:
            raise ValueError("Add a probe point before measuring the range.")
        if len(points) * len(self.items) > MAX_PROBE_VALUES:
            raise ValueError("The selected number of probe readings is too high.")
        for index in points:
            sample, original, adjusted = inspector.pair(index)
            for probe in self.items:
                point = (probe.x, probe.y, probe.radius)
                before, after = patch_at(original, *point), patch_at(adjusted, *point)
                yield Reading(probe, index, sample.shot_id, before["size"],
                              before["luma_mean"], after["luma_mean"],
                              before["mean"], after["mean"])


def find_extremes(readings):
    records = tuple(readings)
    if not records:
        return None
    return (min(records, key=lambda row: (row.change, row.frame)),
            max(records, key=lambda row: (row.change, -row.frame)))


def for_probe(readings, probe):
    return tuple(row for row in readings if row.probe == probe)

