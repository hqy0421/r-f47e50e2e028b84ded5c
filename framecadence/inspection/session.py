from dataclasses import dataclass
from hashlib import sha256

from ..colour.raster import apply_look, mask_excursions, patch_at
from ..exchange import encode_project, make_reference
from ..mapping import Timeline
from ..pixels import HEADER, render
from .scopes import failures, signals


def project_key(project):
    return sha256(encode_project(project)).hexdigest()


@dataclass(frozen=True)
class Picture:
    reference: dict
    original: bytes
    graded: bytes
    first: object
    second: object
    limits: object

    def raster(self, mode):
        if mode == "source":
            return self.original
        if mode == "proof":
            return self.graded
        if mode == "heat":
            return mask_excursions(self.graded, self.limits)
        raise ValueError("Unknown inspection picture.")

    def patch(self, x, y, radius):
        return (
            patch_at(self.original, x, y, radius),
            patch_at(self.graded, x, y, radius),
        )

    def summary(self):
        return {
            "reference": self.reference,
            "before": self.first.summary(),
            "after": self.second.summary(),
            "change": failures(self.first, self.second),
        }


class Inspector:
    def __init__(self, project, look, limits):
        self.project = project
        self.timeline = Timeline(project)
        self.project_hash = project_key(project)
        self.look = look.checked()
        self.limits = limits.checked()

    def pair(self, number):
        sample = self.timeline.sample(number)
        original = render(self.project, sample)
        return sample, original, apply_look(original, self.look)

    def inspect(self, number):
        sample, original, proof = self.pair(number)
        reference, canonical = make_reference(self.project, sample)
        if canonical[len(HEADER):] != original:
            raise ValueError("Proof source image does not match the conform reference.")
        return Picture(
            reference, original, proof,
            signals(original, self.limits), signals(proof, self.limits),
            self.limits,
        )

    def measure(self, number):
        sample, original, proof = self.pair(number)
        original_stats = signals(original, self.limits, detailed=False)
        proof_stats = signals(proof, self.limits, detailed=False)
        return {
            "program_frame": sample.output, "shot": sample.shot_id,
            "reel": sample.reel_id, "source_frame": sample.frame,
            "before": original_stats.summary(), "after": proof_stats.summary(),
            "change": failures(original_stats, proof_stats),
        }

