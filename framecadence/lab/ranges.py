import csv
from io import StringIO
import tkinter as tk
from tkinter import filedialog, ttk

from ..exchange import _replace_bytes
from ..proof.archive import build_proof, save_proof
from ..proof.ranges import MAX_PROOF_FRAMES, Span, audit_span, flagged, in_one_shot, named_range
from ..proof.portable import save_handoff
from .audit import AuditOverview

STAT_FIELDS = ("under", "over", "spread", "clipped", "luma_min", "luma_max", "luma_mean")


def csv_text(value):
    if isinstance(value, str) and value.lstrip().startswith(("=", "@", "+", "-")):
        return "'" + value
    return value


def write_range_csv(path, inspector, rows):
    output = StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow([
        "project", "look", "frame", "shot", "reel", "source_frame", "state",
        *(f"{side}_{metric}" for side in ("before", "after") for metric in STAT_FIELDS),
    ])
    for item in rows:
        writer.writerow(csv_text(value) for value in (
            inspector.project.title, inspector.look.label,
            item["program_frame"], item["shot"], item["reel"], item["source_frame"], item["state"],
            *(item[side][metric] for side in ("before", "after") for metric in STAT_FIELDS),
        ))
    _replace_bytes(path, output.getvalue().encode("utf-8-sig"))


class RangePanel(ttk.Frame):
    def __init__(self, parent, inspector, cursor, go, notify):
        super().__init__(parent, padding=8)
        self.inspector, self.cursor, self.go, self.notify = inspector, cursor, go, notify
        self.rows = []
        self.request = None
        self.timer = None
        self.selection = None
        self.first = tk.StringVar()
        self.last = tk.StringVar()
        self.stride = tk.StringVar()
        self.only_flags = tk.BooleanVar(value=False)
        self.progress = tk.StringVar(value="No frames analysed.")
        self.bind("<Destroy>", self.destroyed, add="+")
        settings = ttk.Frame(self)
        settings.pack(fill="x")
        for text, var in (("First", self.first), ("Last", self.last), ("Sample every", self.stride)):
            ttk.Label(settings, text=text).pack(side="left")
            ttk.Entry(settings, textvariable=var, width=7).pack(side="left", padx=(3, 9))
        ttk.Button(settings, text="Current shot", command=self.set_current_shot).pack(side="left")
        self.set_current_shot()

        controls = ttk.Frame(self)
        controls.pack(fill="x", pady=7)
        self.analyse_button = ttk.Button(controls, text="Measure range", command=self.start)
        self.analyse_button.pack(side="left")
        self.cancel_button = ttk.Button(controls, text="Cancel", command=self.cancel)
        self.cancel_button.state(["disabled"])
        self.cancel_button.pack(side="left", padx=4)
        ttk.Checkbutton(controls, text="Excursions only", variable=self.only_flags,
                        command=self.draw).pack(side="left", padx=5)
        ttk.Button(controls, text="Measure CSV…", command=self.export_csv).pack(side="right")
        ttk.Button(controls, text="Browser proof…", command=self.export_browser).pack(side="right")
        ttk.Button(controls, text="Proof ZIP…", command=self.export_archive).pack(side="right", padx=5)
        ttk.Label(self, textvariable=self.progress).pack(anchor="w", pady=(0, 4))

        tabs = ttk.Notebook(self)
        tabs.pack(fill="both", expand=True)
        group = ttk.Frame(tabs)
        tabs.add(group, text="Sampled frames")
        self.overview = AuditOverview(tabs, self.inspect_measured, self.notify)
        tabs.add(self.overview, text="By shot")
        headings = (
            ("frame", "Programme", 90), ("shot", "Shot", 110), ("range", "Luma proof", 90),
            ("over", "Out of luma range", 125), ("spread", "Colour spread", 115), ("state", "Status", 170),
        )
        self.tree = ttk.Treeview(group, columns=tuple(key for key, _, _ in headings),
                                 show="headings", selectmode="browse", height=11)
        bar = ttk.Scrollbar(group, command=self.tree.yview)
        self.tree.configure(yscrollcommand=bar.set)
        self.tree.pack(side="left", expand=True, fill="both")
        bar.pack(side="right", fill="y")
        for key, title, width in headings:
            self.tree.heading(key, text=title)
            self.tree.column(key, width=width, minwidth=65)
        self.tree.bind("<Double-1>", self.open_selected)
        self.tree.bind("<Return>", self.open_selected)
        ttk.Label(self, text="Open a measured row to inspect the full assembled and adjusted pictures.").pack(anchor="w")

    def destroyed(self, event):
        if event.widget == self and self.timer:
            self.after_cancel(self.timer)

    def set_current_shot(self):
        span = in_one_shot(self.inspector().timeline, self.cursor())
        self.first.set(span.first)
        self.last.set(span.last)
        self.stride.set(span.stride)

    def read_span(self):
        try:
            span = Span(int(self.first.get()), int(self.last.get()), int(self.stride.get()))
        except ValueError as error:
            raise ValueError("Enter whole programme frame numbers and sample step.") from error
        return span.checked(self.inspector().project.length)

    def start(self):
        try:
            span, inspector = self.read_span(), self.inspector()
            count = len(span.points(inspector.project.length))
        except ValueError as error:
            self.notify(str(error), True)
            return
        self.selection = None
        self.overview.set_result(None)
        self.rows = []
        self.request = (inspector, span, iter(audit_span(inspector, span)), count)
        self.analyse_button.state(["disabled"])
        self.cancel_button.state(["!disabled"])
        self.draw()
        self._next()

    def _next(self):
        self.timer = None
        if self.request is None:
            return
        inspector, span, work, count = self.request
        try:
            row = next(work)
        except StopIteration:
            self.selection = (inspector, span, tuple(self.rows))
            self.overview.set_result(self.selection)
            count_flags = sum(flagged(row) for row in self.rows)
            self._finish(f"{named_range(inspector.project, span)} · {count_flags} of {count} flagged.")
            return
        except ValueError as error:
            self._finish(str(error))
            self.notify(str(error), True)
            return
        self.rows.append(row)
        if not self.only_flags.get() or flagged(row):
            self.insert(row)
        self.progress.set(f"Measuring {len(self.rows)} / {count}")
        self.timer = self.after(1, self._next)

    def _finish(self, message):
        self.request = None
        self.analyse_button.state(["!disabled"])
        self.cancel_button.state(["disabled"])
        self.progress.set(message)

    def cancel(self):
        if not self.request:
            return
        if self.timer:
            self.after_cancel(self.timer)
            self.timer = None
        done = len(self.rows)
        self.rows = []
        self.draw()
        self._finish(f"Cancelled after {done} frames. No incomplete report was kept.")

    def insert(self, row):
        proof = row["after"]
        self.tree.insert("", "end", iid=str(row["program_frame"]), values=(
            row["program_frame"], row["shot"], f"{proof['luma_min']}–{proof['luma_max']}",
            proof["under"] + proof["over"], proof["spread"], row["state"],
        ))

    def draw(self):
        self.tree.delete(*self.tree.get_children())
        for row in self.rows:
            if not self.only_flags.get() or flagged(row):
                self.insert(row)

    def open_selected(self, event=None):
        values = self.tree.selection()
        if values:
            self.inspect_measured(int(values[0]))

    def inspect_measured(self, frame):
        snapshot = self.selection or self.request
        if snapshot:
            self.go(frame, snapshot[0])
        else:
            self.notify("There is no measured view for this frame.", True)

    def export_csv(self):
        if not self.selection:
            self.notify("Measure the range before exporting a report.", True)
            return
        path = filedialog.asksaveasfilename(parent=self, title="Save range measurements",
                                            defaultextension=".csv", filetypes=[("CSV", "*.csv")])
        if path:
            self.save_csv_path(path)

    def save_csv_path(self, path):
        if not self.selection:
            raise ValueError("Measure the range before saving.")
        try:
            inspector, _, rows = self.selection
            write_range_csv(path, inspector, rows)
            self.notify("Saved measurements using the look from the completed audit.")
        except (OSError, ValueError) as error:
            self.notify(str(error), True)

    def export_archive(self):
        try:
            span = self.read_span()
            span.points(self.inspector().project.length, MAX_PROOF_FRAMES)
        except ValueError as error:
            self.notify(str(error), True)
            return
        path = filedialog.asksaveasfilename(parent=self, title="Save portable colour proof",
                                            defaultextension=".zip", filetypes=[("Proof ZIP", "*.zip")])
        if path:
            self.archive_path(path, span)

    def export_browser(self):
        try:
            span = self.read_span()
            span.points(self.inspector().project.length, MAX_PROOF_FRAMES)
        except ValueError as error:
            self.notify(str(error), True)
            return
        path = filedialog.asksaveasfilename(parent=self, title="Save a browser proof",
                                            defaultextension=".html", filetypes=[("HTML", "*.html")])
        if path:
            self.browser_path(path, span)

    def browser_path(self, path, span=None):
        try:
            proof = build_proof(self.inspector(), span or self.read_span())
            save_handoff(path, proof)
            self.notify(f"Saved a self-contained browser proof with {len(proof.frames)} frames.")
        except (OSError, ValueError) as error:
            self.notify(str(error), True)

    def archive_path(self, path, span=None):
        try:
            span = span or self.read_span()
            candidate = build_proof(self.inspector(), span)
            save_proof(path, candidate)
            self.notify(f"Saved {len(candidate.frames)} frames with before and after rasters.")
        except (OSError, ValueError) as error:
            self.notify(str(error), True)

