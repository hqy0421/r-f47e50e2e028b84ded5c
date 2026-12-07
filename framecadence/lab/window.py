from collections import OrderedDict
import tkinter as tk
from tkinter import filedialog, ttk

from ..colour.look import Look
from ..inspection.scopes import Limits
from ..inspection.session import Inspector
from ..proof.archive import read_proof
from .archive import ArchiveWindow
from .controls import LevelEditor
from .notebook import NotesPanel
from .picture import PairView
from .ranges import RangePanel
from .probes import ProbePanel
from .scopes import ScopeDisplay

MAX_RECENT_PICTURES = 12


class LabWindow:
    def __init__(self, parent, project, frame):
        self.project = project
        self.inspector = Inspector(project, Look(), Limits())
        self.recent = OrderedDict()
        self.cursor = frame
        self.window = tk.Toplevel(parent)
        self.window.title("FrameCadence · Colour proof desk")
        self.window.geometry("1060x760")
        self.window.minsize(885, 660)
        self.window.protocol("WM_DELETE_WINDOW", self.close)
        self.status = tk.StringVar()
        self.counts = tk.StringVar()
        self.position = tk.StringVar(value=str(frame))
        self.summary = tk.StringVar()

        shell = ttk.Frame(self.window, padding=(14, 9))
        shell.pack(fill="both", expand=True)
        header = ttk.Frame(shell)
        header.pack(fill="x", pady=(0, 9))
        ttk.Label(header, text=project.title, font=("TkDefaultFont", 15, "bold")).pack(side="left")
        ttk.Button(header, text="Open portable proof…", command=self.open_archive).pack(side="right")
        ttk.Label(shell, text="The desk is attached to the conform as it looked when opened.").pack(anchor="w")
        navigation = ttk.Frame(shell)
        navigation.pack(fill="x", pady=(5, 7))
        ttk.Button(navigation, text="Previous", command=lambda: self.seek(self.cursor - 1)).pack(side="left")
        ttk.Button(navigation, text="Next", command=lambda: self.seek(self.cursor + 1)).pack(side="left", padx=4)
        ttk.Label(navigation, text="Programme frame").pack(side="left", padx=(9, 5))
        entry = ttk.Entry(navigation, textvariable=self.position, width=10)
        entry.pack(side="left")
        entry.bind("<Return>", self.jump)
        ttk.Button(navigation, text="Inspect", command=self.jump).pack(side="left", padx=4)
        ttk.Label(navigation, textvariable=self.summary).pack(side="left", padx=8)
        self.window.bind("<Alt-Left>", lambda event: self.seek(self.cursor - 1))
        self.window.bind("<Alt-Right>", lambda event: self.seek(self.cursor + 1))

        self.pages = ttk.Notebook(shell)
        self.pages.pack(fill="both", expand=True)
        self.grade_page = ttk.Frame(self.pages, padding=10)
        self.pages.add(self.grade_page, text="Picture and levels")
        self._grade_content()
        self.ranges = RangePanel(self.pages, lambda: self.inspector, lambda: self.cursor, self.go, self.notify)
        self.pages.add(self.ranges, text="Range checks")
        self.probes = ProbePanel(self.pages, lambda: self.inspector, self.get_probe,
                                 self.ranges.read_span, self.go, self.notify)
        self.pages.add(self.probes, text="Probe route")
        self.notes = NotesPanel(self.pages, project, lambda: self.cursor, self.go, self.notify)
        self.pages.add(self.notes, text="Proof notes")

        self.message = ttk.Label(shell, textvariable=self.status, wraplength=810)
        self.message.pack(fill="x", pady=(6, 0))
        self.seek(frame)

    def _grade_content(self):
        layout = self.grade_page
        layout.columnconfigure(0, weight=1)
        layout.rowconfigure(1, weight=1)
        self.pair = PairView(layout)
        self.pair.grid(row=0, column=0, sticky="ew", padx=(0, 9))
        self.controls = LevelEditor(layout, self.apply, self.notify)
        self.controls.grid(row=0, column=1, rowspan=2, sticky="n", padx=6)
        self.controls.fill(self.inspector.look, self.inspector.limits)
        scope_box = ttk.Frame(layout)
        scope_box.grid(row=1, column=0, sticky="nsew", padx=(0, 9))
        ttk.Label(scope_box, textvariable=self.counts, wraplength=545).pack(anchor="w", pady=(0, 6))
        self.scope = ScopeDisplay(scope_box)
        self.scope.pack(fill="both", expand=True)

    def get_probe(self):
        try:
            radius = int(self.pair.radius.get())
        except ValueError:
            radius = 0
        return self.pair.x, self.pair.y, radius

    def notify(self, value, error=False):
        self.status.set(value)
        self.message.configure(foreground="#a2362e" if error else "#194e62")

    def apply(self, look, limits):
        self.inspector = Inspector(self.project, look, limits)
        self.recent.clear()
        self.seek(self.cursor)
        self.notify(f"{look.label} applied to the proof view.")

    def jump(self, event=None):
        try:
            frame = int(self.position.get())
            if not 0 <= frame < self.project.length:
                raise ValueError(f"Programme frames run from 0 to {self.project.length - 1}.")
        except ValueError as error:
            self.notify(str(error), True)
            return
        self.seek(frame)

    def lookup(self, frame):
        if frame not in self.recent:
            self.recent[frame] = self.inspector.inspect(frame)
        self.recent.move_to_end(frame)
        if len(self.recent) > MAX_RECENT_PICTURES:
            self.recent.popitem(last=False)
        return self.recent[frame]

    def seek(self, frame):
        self.cursor = min(max(frame, 0), self.project.length - 1)
        picture = self.lookup(self.cursor)
        self.position.set(self.cursor)
        self.summary.set(f"{self.cursor} / {self.project.length - 1} · exact {picture.reference['program_seconds']} s")
        self.pair.set_picture(picture)
        self.scope.set_picture(picture)
        self.notes.cursor_changed()
        counts = picture.second.counts
        total = counts.pixels
        self.counts.set(
            f"Proof luma: {picture.second.luma_min}–{picture.second.luma_max}  · "
            f"{counts.under} below, {counts.over} above, {counts.spread} above spread  · {total} checked pixels"
        )

    def go(self, frame, snapshot=None):
        if snapshot is not None and snapshot is not self.inspector:
            self.inspector = snapshot
            self.controls.fill(snapshot.look, snapshot.limits)
            self.recent.clear()
            self.notify("Restored the look recorded by the selected measurement.")
        self.seek(frame)
        self.pages.select(self.grade_page)

    def open_archive(self):
        path = filedialog.askopenfilename(parent=self.window, title="Open portable colour proof",
                                           filetypes=[("Proof ZIP", "*.zip")])
        if path:
            self.open_archive_path(path)

    def open_archive_path(self, path):
        try:
            proof = read_proof(path)
            result = ArchiveWindow(self.window, proof)
            self.notify("Portable proof reproduced successfully from its recorded look.")
            return result
        except (OSError, ValueError) as error:
            self.notify(str(error), True)
            return None

    def close(self):
        if self.notes.confirm_discard():
            self.window.destroy()

