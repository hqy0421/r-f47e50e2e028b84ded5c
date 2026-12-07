import csv
from pathlib import Path
from tempfile import TemporaryDirectory
import time
import tkinter as tk
import unittest

from framecadence.desktop import Workbench
from framecadence.exchange import load_project
from framecadence.proof.archive import read_proof
from framecadence.proof.settings import load_setup
from framecadence.session import Session

ROOT = Path(__file__).resolve().parents[1]


class ProofFlow(unittest.TestCase):
    def test_native_proof_window_and_export(self):
        root = tk.Tk()
        try:
            app = Workbench(root, Session(load_project(ROOT / "examples/station.json")))
            app.seek(2)
            window = app.open_colour_proof()
            root.update()
            view = window.pair.picture
            self.assertEqual(view.reference["program_frame"], 2)
            window.controls.name.set("Studio review")
            window.controls.saturation.set(0)
            window.controls.limit_vars["high"].set("155")
            window.controls.commit()
            root.update()
            current = window.pair.picture
            self.assertNotEqual(current.original, current.graded)
            self.assertEqual(current.original, view.original)
            self.assertEqual(app.session.cursor, 2)
            self.assertFalse(app.session.dirty)
            window.ranges.first.set(17)
            window.ranges.last.set(23)
            window.ranges.stride.set(3)
            window.pages.select(window.ranges)
            window.ranges.start()
            deadline = time.monotonic() + 5
            while window.ranges.request and time.monotonic() < deadline:
                root.update()
                time.sleep(.01)
            self.assertEqual(len(window.ranges.selection[2]), 3)
            self.assertEqual(len(window.ranges.overview.grouped), 2)
            window.notes.text.set("Look at yellow shadows")
            window.notes.add()
            window.probes.name.set("Anchor")
            window.probes.x.set(12)
            window.probes.y.set(14)
            window.probes.add()
            window.probes.run()
            self.assertEqual(len(window.probes.result[2]), 3)
            with TemporaryDirectory() as scratch:
                path = Path(scratch)
                window.ranges.archive_path(path / "view.zip")
                window.ranges.browser_path(path / "view.html")
                window.ranges.save_csv_path(path / "measure.csv")
                window.ranges.overview.save_path(path / "shot-summary.csv")
                window.notes.save_path(path / "notes.json")
                from framecadence.proof.settings import Setup
                window.controls.export_setup_path(path / "setting.json", Setup(window.inspector.look, window.inspector.limits))
                self.assertTrue(load_setup(path / "setting.json").matches(window.inspector))
                window.notes.open_path(path / "notes.json")
                self.assertEqual(window.notes.book.notes[0].label, "Look at yellow shadows")
                self.assertEqual(read_proof(path / "view.zip").frames[0].number, 17)
                reopened = window.open_archive_path(path / "view.zip")
                reopened.show(1)
                self.assertIn("frame 20", reopened.meta.cget("text"))
                self.assertIn("data:image/png;base64,", (path / "view.html").read_text(encoding="utf8"))
                with (path / "measure.csv").open(encoding="utf-8-sig", newline="") as stream:
                    self.assertEqual([row["frame"] for row in csv.DictReader(stream)], ["17", "20", "23"])
        finally:
            root.destroy()


if __name__ == "__main__":
    unittest.main()

