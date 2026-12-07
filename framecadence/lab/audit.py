import csv
from io import StringIO
import tkinter as tk
from tkinter import filedialog, ttk

from ..exchange import _replace_bytes
from ..inspection.rollup import METRICS, by_shot, changes, strongest

BLUE = "#5991d2"
ORANGE = "#da9262"


def ratio(value):
    return f"{value:.2f}%"


def csv_item(value):
    if isinstance(value, str) and value.lstrip().startswith(("=", "@", "+", "-")):
        return "'" + value
    return value


class TrendPlot(tk.Canvas):
    def __init__(self, parent, go):
        super().__init__(parent, background="#192832", height=150, highlightthickness=0)
        self.go = go
        self.data = ()
        self.slots = ()
        self.bind("<Configure>", self.draw)
        self.bind("<Button-1>", self.select)

    def set_series(self, series):
        self.data = tuple(series)
        self.draw()

    def draw(self, event=None):
        self.delete("all")
        self.slots = ()
        width, height = self.winfo_width(), self.winfo_height()
        if not self.data or width < 100 or height < 70:
            return
        baseline = height / 2
        maximum = max(abs(row[2]) for row in self.data)
        scale = (baseline - 24) / max(maximum, .5)
        start = 58
        step = (width - start - 14) / len(self.data)
        self.create_line(start, baseline, width - 12, baseline, fill="#728390")
        self.create_text(start - 5, baseline, anchor="e", text="0 pp", fill="#c9dee7")
        points = []
        before_shot = None
        for i, (frame, shot, delta) in enumerate(self.data):
            center = start + (i + .5) * step
            offset = max(1.0, step * .29)
            top = baseline - delta * scale
            if before_shot is not None and shot != before_shot:
                boundary = start + i * step
                self.create_line(boundary, 12, boundary, height - 17, fill="#435766", dash=(2, 3))
            if delta:
                self.create_rectangle(center - offset, min(baseline, top), center + offset, max(baseline, top),
                                      fill=ORANGE if delta > 0 else BLUE, outline="")
            else:
                self.create_line(center-offset, baseline, center+offset, baseline, fill="#e0eefa")
            points.append((center, frame))
            before_shot = shot
        for position, label in ((0, self.data[0][0]), (-1, self.data[-1][0])):
            self.create_text(points[position][0], height - 12, text=str(label), fill="#c9dee7")
        self.slots = tuple(points)
        self.create_text(5, 6, text="More affected", anchor="nw", fill="#f3b58a")
        self.create_text(5, height - 7, text="Less affected", anchor="sw", fill="#9abff0")

    def select(self, event):
        if self.slots:
            _, frame = min(self.slots, key=lambda row: abs(row[0] - event.x))
            self.go(frame)


class AuditOverview(ttk.Frame):
    def __init__(self, parent, jump, notify):
        super().__init__(parent, padding=(4, 6))
        self.jump, self.notify = jump, notify
        self.snapshot = None
        self.grouped = ()
        self.metric = tk.StringVar(value=next(iter(METRICS)))
        bar = ttk.Frame(self)
        bar.pack(fill="x", pady=(0, 4))
        ttk.Label(bar, text="Measurement").pack(side="left")
        field = ttk.Combobox(bar, state="readonly", values=tuple(METRICS),
                            textvariable=self.metric, width=19)
        field.pack(side="left", padx=4)
        field.bind("<<ComboboxSelected>>", self.draw)
        self.export_action = ttk.Button(bar, text="Shot summary CSV…", command=self.export)
        self.export_action.pack(side="right")
        self.description = ttk.Label(self, wraplength=750)
        self.description.pack(anchor="w", pady=2)
        self.trend = TrendPlot(self, self.jump)
        self.trend.pack(fill="x", pady=3)

        headings = (
            ("shot", "Shot", 90), ("n", "Sampled", 70), ("source", "Assembled", 84),
            ("proof", "Proof", 75), ("added", "New", 60), ("cleared", "Cleared", 70),
            ("peak", "Proof peak", 85), ("frame", "Peak frame", 85),
        )
        self.table = ttk.Treeview(self, columns=tuple(row[0] for row in headings),
                                  show="headings", selectmode="browse", height=6)
        for key, caption, width in headings:
            self.table.heading(key, text=caption)
            self.table.column(key, width=width, minwidth=41)
        self.table.pack(fill="both", expand=True)
        self.table.bind("<Double-1>", self.peak_clicked)
        self.table.bind("<Return>", self.peak_clicked)
        self.draw()

    def set_result(self, snapshot):
        self.snapshot = snapshot
        self.draw()

    def draw(self, event=None):
        key = METRICS[self.metric.get()]
        self.table.delete(*self.table.get_children())
        self.export_action.state(["!disabled"] if self.snapshot else ["disabled"])
        if not self.snapshot:
            self.grouped = ()
            self.description.config(text="Complete a range measurement to compare each sampled shot.")
            self.trend.set_series(())
            return
        inspector, span, rows = self.snapshot
        self.grouped = by_shot(rows, key)
        series = changes(rows, key)
        leading = strongest(series, 1)
        detail = ""
        if leading:
            frame, shot, value = leading[0]
            detail = f" Largest shift {value:+.2f} points in {shot} at {frame}."
        self.description.config(text=f"{inspector.look.label} · sampled {len(rows)} frames." + detail)
        for i, row in enumerate(self.grouped):
            self.table.insert("", "end", iid=str(i), values=(
                row.shot, row.count, row.before_affected, row.after_affected,
                row.newly_affected, row.cleared, ratio(row.after_peak.value), row.after_peak.frame,
            ))
        self.trend.set_series(series)

    def peak_clicked(self, event=None):
        selected = self.table.selection()
        if selected:
            row = self.grouped[int(selected[0])]
            self.jump(row.after_peak.frame)

    def export(self):
        if not self.snapshot:
            return
        path = filedialog.asksaveasfilename(parent=self, title="Save sampled shot summary",
                                            defaultextension=".csv", filetypes=[("CSV", "*.csv")])
        if path:
            self.save_path(path)

    def save_path(self, path):
        if not self.snapshot:
            raise ValueError("Measure the range before saving a shot summary.")
        inspector, span, _ = self.snapshot
        target = StringIO(newline="")
        writer = csv.writer(target)
        writer.writerow([
            "project", "look", "measurement", "range_first", "range_last", "stride",
            "shot", "sampled", "first", "last", "original_affected", "proof_affected",
            "newly_affected", "cleared", "before_peak_percent", "before_peak_frame",
            "proof_peak_percent", "proof_peak_frame",
        ])
        for row in self.grouped:
            writer.writerow(csv_item(value) for value in [
                inspector.project.title, inspector.look.label, self.metric.get(),
                span.first, span.last, span.stride, row.shot, row.count, row.first, row.last,
                row.before_affected, row.after_affected, row.newly_affected, row.cleared,
                row.before_peak.value, row.before_peak.frame, row.after_peak.value, row.after_peak.frame,
            ])
        try:
            _replace_bytes(path, target.getvalue().encode("utf-8-sig"))
            self.notify("Saved the sampled shot summary.")
        except OSError as error:
            self.notify(str(error), True)

