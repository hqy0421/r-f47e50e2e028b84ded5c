"""Editable media and cut-list contracts."""

from dataclasses import dataclass, replace
from fractions import Fraction

RASTER_WIDTH = 192
RASTER_HEIGHT = 108
MAX_TIMELINE = 120_000


def rational(value):
    if type(value) not in (int, str, Fraction):
        raise ValueError("Enter a whole number, decimal or fraction.")
    try:
        result = Fraction(value)
    except (ValueError, ZeroDivisionError) as error:
        raise ValueError("Enter a valid fraction with a nonzero denominator.") from error
    return result


@dataclass(frozen=True)
class Reel:
    id: str
    label: str
    fps: Fraction
    frames: int
    palette: str
    seed: int
    cadence: tuple[int, ...] = ()
    first: str = "top"

    @property
    def units(self):
        if not self.cadence:
            return self.frames
        cycles, tail = divmod(self.frames, len(self.cadence))
        return cycles * sum(self.cadence) + sum(self.cadence[:tail])

    @property
    def unit_rate(self):
        if self.cadence:
            return self.fps * Fraction(sum(self.cadence), len(self.cadence))
        return self.fps


@dataclass(frozen=True)
class Shot:
    id: str
    reel_id: str
    start: Fraction
    length: int
    speed: Fraction


@dataclass(frozen=True)
class Project:
    title: str
    fps: Fraction
    reels: tuple[Reel, ...]
    shots: tuple[Shot, ...]

    @property
    def length(self):
        return sum(shot.length for shot in self.shots)

    def reel(self, reel_id):
        for reel in self.reels:
            if reel.id == reel_id:
                return reel
        raise ValueError(f"Unknown reel: {reel_id}")

    def shot(self, shot_id):
        for shot in self.shots:
            if shot.id == shot_id:
                return shot
        raise ValueError(f"Unknown shot: {shot_id}")


def step(project, shot):
    return project.reel(shot.reel_id).unit_rate * shot.speed / project.fps


def validate(project):
    if type(project.title) is not str or not project.title.strip():
        raise ValueError("Give the project a title.")
    if not 1 <= project.fps <= 120:
        raise ValueError("Program rate must be from 1 to 120 fps.")
    if not project.shots or not project.reels:
        raise ValueError("The project needs at least one reel and shot.")
    for records in (project.reels, project.shots):
        ids = [record.id for record in records]
        if any(type(key) is not str or not key.strip() for key in ids):
            raise ValueError("Reel and shot IDs must be nonempty text.")
        if len(set(ids)) != len(ids):
            raise ValueError("Reel and shot IDs must be unique within their lists.")
    for reel in project.reels:
        if type(reel.label) is not str or not reel.label.strip():
            raise ValueError(f"{reel.id}: give the reel a label.")
        if not 1 <= reel.fps <= 120 or type(reel.frames) is not int or reel.frames < 1:
            raise ValueError(f"{reel.id}: invalid source rate or frame count.")
        if (reel.palette not in ("amber", "lagoon", "plum") or
                type(reel.seed) is not int or reel.first not in ("top", "bottom")):
            raise ValueError(f"{reel.id}: invalid palette, seed or first field.")
        if len(reel.cadence) > 24 or any(type(n) is not int or n not in (2, 3) for n in reel.cadence):
            raise ValueError(f"{reel.id}: use a cycle of 2 and 3 counts, up to 24 entries.")
    for shot in project.shots:
        reel = project.reel(shot.reel_id)
        if type(shot.length) is not int or shot.length < 1:
            raise ValueError(f"{shot.id}: keep at least one program frame.")
        if not Fraction(1, 16) <= shot.speed <= 16 or shot.start < 0:
            raise ValueError(f"{shot.id}: invalid source in or speed (1/16× to 16×).")
        last = shot.start + (shot.length - 1) * step(project, shot)
        if last >= reel.units:
            kind = "fields" if reel.cadence else "frames"
            raise ValueError(f"{shot.id}: last sample {last} exceeds {reel.units} source {kind}.")
    if project.length > MAX_TIMELINE:
        raise ValueError(f"Keep the cut list within {MAX_TIMELINE} program frames.")
    return project


def put_shot(project, shot):
    project.reel(shot.reel_id)
    if any(item.id == shot.id for item in project.shots):
        shots = tuple(shot if item.id == shot.id else item for item in project.shots)
    else:
        shots = project.shots + (shot,)
    return validate(replace(project, shots=shots))


def update_reel(project, reel):
    project.reel(reel.id)
    reels = tuple(reel if item.id == reel.id else item for item in project.reels)
    return validate(replace(project, reels=reels))


def roll_cut(project, left_id, delta):
    """Move the junction while preserving the right shot's absolute sampling line."""
    for index, left in enumerate(project.shots[:-1]):
        if left.id == left_id:
            right = project.shots[index + 1]
            revised_left = replace(left, length=left.length + delta)
            revised_right = replace(right, length=right.length - delta,
                                    start=right.start + delta * step(project, right))
            shots = project.shots[:index] + (revised_left, revised_right) + project.shots[index + 2:]
            return validate(replace(project, shots=shots))
    raise ValueError("Select a shot with a following cut.")


def split_shot(project, shot_id, offset, new_id=None):
    """Split a shot at a program-frame offset without changing any source address.

    The right half begins at the selected program frame and inherits the exact
    source-in that frame already sampled, so both halves keep the original
    sampling line. An offset of zero or past the shot is not a split.
    """
    for index, shot in enumerate(project.shots):
        if shot.id == shot_id:
            if type(offset) is not int or not 0 < offset < shot.length:
                raise ValueError("Split on a frame inside the shot, not its first frame or its cut.")
            if new_id is None:
                new_id = f"{shot.id}-split"
            candidate = new_id
            suffix = 2
            while any(item.id == candidate for item in project.shots):
                candidate = f"{new_id}-{suffix}"
                suffix += 1
            left = replace(shot, length=offset)
            right = replace(shot, id=candidate, length=shot.length - offset,
                            start=shot.start + offset * step(project, shot))
            shots = project.shots[:index] + (left, right) + project.shots[index + 1:]
            return validate(replace(project, shots=shots))
    raise ValueError(f"Unknown shot: {shot_id}")
