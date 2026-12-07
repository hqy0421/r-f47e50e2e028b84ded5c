from dataclasses import dataclass

METRICS = {
    "Luma below floor": "under",
    "Luma above ceiling": "over",
    "Colour spread": "spread",
    "At RGB endpoint": "clipped",
}


def counts(rows, side, metric):
    return tuple(row[side][metric] for row in rows)


def percentages(rows, side, metric):
    return tuple(100 * row[side][metric] / row[side]["pixels"] for row in rows)


@dataclass(frozen=True)
class Finding:
    value: float
    frame: int


@dataclass(frozen=True)
class ShotReview:
    shot: str
    first: int
    last: int
    count: int
    before_affected: int
    after_affected: int
    newly_affected: int
    cleared: int
    before_peak: Finding
    after_peak: Finding

    @property
    def change(self):
        return self.after_affected - self.before_affected

    def sample_count(self):
        return f"{self.first}–{self.last} · {self.count} sampled"


def affected_frames(rows, side, metric):
    return {row["program_frame"] for row in rows if row[side][metric] > 0}


def peak(rows, side, metric):
    ratios = percentages(rows, side, metric)
    index = ratios.index(max(ratios))
    return Finding(ratios[index], rows[index]["program_frame"])


def review_shot(shot, items, metric):
    before = affected_frames(items, "before", metric)
    after = affected_frames(items, "after", metric)
    return ShotReview(
        shot, items[0]["program_frame"], items[-1]["program_frame"], len(items),
        len(before), len(after), len(after - before), len(before - after),
        peak(items, "before", metric), peak(items, "after", metric),
    )


def by_shot(rows, metric):
    if metric not in METRICS.values():
        raise ValueError("Unsupported measurement kind.")
    groups = {}
    for row in rows:
        groups.setdefault(row["shot"], []).append(row)
    return tuple(review_shot(shot, items, metric) for shot, items in groups.items())


def changes(rows, metric):
    values = []
    for row in rows:
        p = row["after"]["pixels"]
        before, after = row["before"][metric], row["after"][metric]
        values.append((row["program_frame"], row["shot"], (after - before) * 100 / p))
    return tuple(values)


def strongest(departures, limit=6):
    return sorted(departures, key=lambda row: (-abs(row[2]), row[0]))[:limit]

