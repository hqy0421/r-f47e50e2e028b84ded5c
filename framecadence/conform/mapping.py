"""Exact output-to-source address resolution for frames and repeated fields."""

from bisect import bisect_right
from dataclasses import dataclass
from fractions import Fraction
from itertools import accumulate

from .project import step


@dataclass(frozen=True)
class Field:
    frame: int
    unit: int
    occurrence: int
    parity: str
    synthetic: bool = False


@dataclass(frozen=True)
class Sample:
    output: int
    seconds: Fraction
    shot_id: str
    local: int
    reel_id: str
    cursor: Fraction
    frame: int
    fields: tuple[Field, ...]


def field_at(reel, unit):
    """Resolve the ordered capture field. Frame and unit numbers are zero-based."""
    if not reel.cadence or not 0 <= unit < reel.units:
        raise ValueError("Field index outside the source reel.")
    prefix = (0, *accumulate(reel.cadence))
    cycle, remainder = divmod(unit, prefix[-1])
    cell = bisect_right(prefix, remainder) - 1
    frame = cycle * len(reel.cadence) + cell
    parity = reel.first
    if unit % 2:
        parity = "bottom" if parity == "top" else "top"
    return Field(frame, unit, remainder - prefix[cell] + 1, parity)


class Timeline:
    def __init__(self, project):
        self.project = project
        self.boundaries = (0, *accumulate(shot.length for shot in project.shots))
        self.by_shot = dict(zip((shot.id for shot in project.shots), self.boundaries))
        self.cuts = self.boundaries[1:-1]

    def sample(self, number):
        if not 0 <= number < self.boundaries[-1]:
            raise ValueError("Program frame outside the cut list.")
        index = bisect_right(self.boundaries, number) - 1
        shot = self.project.shots[index]
        reel = self.project.reel(shot.reel_id)
        local = number - self.boundaries[index]
        cursor = shot.start + local * step(self.project, shot)
        unit = int(cursor)
        if reel.cadence:
            first = field_at(reel, unit)
            if unit + 1 < reel.units:
                second = field_at(reel, unit + 1)
            else:
                opposite = "bottom" if first.parity == "top" else "top"
                second = Field(first.frame, first.unit, first.occurrence, opposite, synthetic=True)
            frame, fields = first.frame, (first, second)
        else:
            frame, fields = unit, ()
        return Sample(number, number / self.project.fps, shot.id, local, reel.id,
                      cursor, frame, fields)
