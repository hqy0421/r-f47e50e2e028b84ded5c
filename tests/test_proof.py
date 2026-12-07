from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from framecadence.colour.look import Levels, Look
from framecadence.colour.raster import PIXELS, apply_look, patch_at
from framecadence.exchange import load_project, make_reference
from framecadence.inspection.probes import Probe, Route
from framecadence.inspection.rollup import by_shot, changes
from framecadence.inspection.scopes import Limits, signals
from framecadence.inspection.session import Inspector
from framecadence.proof.archive import build_proof, read_proof, save_proof
from framecadence.proof.notes import Note, Notes, load_notes, save_notes
from framecadence.proof.portable import PNG_MAGIC, render_handoff, rgb_png
from framecadence.proof.ranges import Span, audit_span
from framecadence.proof.settings import Setup

ROOT = Path(__file__).resolve().parents[1]


class ProofTest(unittest.TestCase):
    def setUp(self):
        self.project = load_project(ROOT / "examples/station.json")
        self.look = Look("Dark check", green=Levels(9, 190, 120, 7))
        self.limits = Limits(12, 208, 145)
        self.inspector = Inspector(self.project, self.look, self.limits)

    def test_neutral_keeps_actual_assembly_and_scopes_count_all_pixels(self):
        shot = self.inspector.inspect(2)
        self.assertEqual(apply_look(shot.original, Look()), shot.original)
        self.assertNotEqual(shot.original, shot.graded)
        self.assertEqual(shot.reference, make_reference(self.project, self.inspector.timeline.sample(2))[0])
        scope = signals(shot.graded, self.limits)
        self.assertEqual(sum(scope.histograms["luma"]), PIXELS)
        self.assertEqual(sum(map(sum, scope.waveform)), PIXELS)
        self.assertEqual(patch_at(shot.original, 0, 0, 2)["rect"], (0, 0, 3, 3))

    def test_export_archive_and_standalone_html_match_real_rasters(self):
        expected = build_proof(self.inspector, Span(17, 23, 3))
        with TemporaryDirectory() as root:
            file = Path(root) / "portable.zip"
            save_proof(file, expected)
            actual = read_proof(file)
        self.assertEqual(actual, expected)
        self.assertEqual([frame.number for frame in actual.frames], [17, 20, 23])
        self.assertEqual(rgb_png(actual.frames[0].proof)[:8], PNG_MAGIC)
        output = render_handoff(replace(actual, title="<local & check>"), True).decode()
        self.assertIn("&lt;local &amp; check&gt;", output)
        self.assertNotIn("<local & check>", output)
        self.assertEqual(output.count("data:image/png;base64,"), 9)
        self.assertIn('id=\'frame-20\'', output)

    def test_range_summary_preserves_per_shot_order_and_uses_pixel_ratio(self):
        rows = tuple(audit_span(self.inspector, Span(16, 24, 2)))
        combined = by_shot(rows, "spread")
        self.assertEqual(sum(group.count for group in combined), 5)
        self.assertEqual(combined[0].first, 16)
        self.assertEqual(combined[-1].last, 24)
        self.assertEqual([entry[0] for entry in changes(rows, "spread")], [16, 18, 20, 22, 24])

    def test_notes_and_point_identity_survive_reopen(self):
        book = Notes.for_project(self.project)
        book = book.append(Note.from_fields(12, "Review yellow cast", "colour")).toggle(0)
        with TemporaryDirectory() as folder:
            path = Path(folder) / "notes.json"
            save_notes(path, book, self.project)
            self.assertEqual(load_notes(path, self.project), book)
            with self.assertRaisesRegex(ValueError, "different saved"):
                load_notes(path, replace(self.project, title="New"))
        route = Route()
        route.add(Probe("Slate", 190, 106, 2))
        route.add(Probe("Reference edge", 0, 0, 3))
        measured = tuple(route.measure(self.inspector, Span(2, 5, 2)))
        self.assertEqual([item.frame for item in measured], [2, 2, 4, 4])
        self.assertEqual([item.pixels for item in measured], [16, 16, 16, 16])

    def test_setup_rejects_a_mismatch_and_reads_standalone_look(self):
        setup = Setup(self.look, self.limits)
        self.assertEqual(Setup.decode(setup.encode()), setup)
        self.assertEqual(Setup.decode(self.look.encode(), prior_limits=self.limits), setup)
        raw = setup.encode()
        raw["limits"]["high"] = 245
        with self.assertRaisesRegex(ValueError, "identity"):
            Setup.decode(raw)

