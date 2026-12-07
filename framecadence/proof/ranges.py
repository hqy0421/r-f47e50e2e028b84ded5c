from dataclasses import dataclass

MAX_PROOF_FRAMES = 36
MAX_AUDIT_FRAMES = 80


@dataclass(frozen=True)
class Span:
    first: int
    last: int
    stride: int

    def checked(self, length):
        if any(type(value) is not int for value in (self.first, self.last, self.stride)):
            raise ValueError("The first frame, last frame, and step must be whole numbers.")
        if not 0 <= self.first <= self.last < length:
            raise ValueError(f"Choose frames within 0–{length - 1} in order.")
        if self.stride < 1:
            raise ValueError("A sampling step must be at least 1 frame.")
        return self

    def points(self, length, maximum=MAX_AUDIT_FRAMES):
        self.checked(length)
        count = (self.last - self.first) // self.stride + 1
        if count > maximum:
            raise ValueError(f"The selection yields {count} frames. Increase the step for at most {maximum}.")
        return range(self.first, self.last + 1, self.stride)

    def encode(self):
        return {"first": self.first, "last": self.last, "stride": self.stride}

    @classmethod
    def decode(cls, row):
        if type(row) is not dict or set(row) != {"first", "last", "stride"}:
            raise ValueError("Proof range is malformed.")
        return cls(**row)


def frame_state(measured):
    counts = measured["after"]
    if counts["over"] or counts["under"]:
        return "range excursion"
    if counts["spread"]:
        return "colour excursion"
    if counts["clipped"]:
        return "clipped channel"
    return "within review limits"


def flagged(measured):
    return frame_state(measured) != "within review limits"


def group_by_status(rows):
    groups = {}
    for measured in rows:
        status = frame_state(measured)
        if status not in groups:
            groups[status] = []
        groups[status].append(measured["program_frame"])
    return groups


def in_one_shot(timeline, frame):
    sample = timeline.sample(frame)
    shot = timeline.project.shot(sample.shot_id)
    first = timeline.by_shot[shot.id]
    last = first + shot.length - 1
    count = last - first + 1
    step = max(1, (count + MAX_AUDIT_FRAMES - 1) // MAX_AUDIT_FRAMES)
    return Span(first, last, step)


def audit_span(inspector, span):
    for index in span.points(inspector.project.length):
        measured = inspector.measure(index)
        yield dict(measured, state=frame_state(measured))


def named_range(project, span):
    return f"{project.title} | frames {span.first}–{span.last} every {span.stride}"

