import csv
from io import StringIO
import tkinter as tk
from tkinter import filedialog, ttk

from ..exchange import _replace_bytes
from ..inspection.probes import Display, Probe, Route, find_extremes, for_probe
from ..proof.ranges import Span
from .ranges import csv_text


def probe_csv(path, inspector, span, measured):
    stream = StringIO(newline="")
    writer = csv.writer(stream)
    writer.writerow(("project", "look", "range_first", "range_last", "range_step", "probe", "column", "row", "radius",
                     "frame", "shot", "pixels", "original_luma", "proof_luma", "luma_change",
                     "original_r", "original_g", "original_b", "proof_r", "proof_g", "proof_b"))
    for row in measured:
        writer.writerow(csv_text(value) for value in (
            inspector.project.title, inspector.look.label, span.first, span.last, span.stride,
            row.probe.name, row.probe.x, row.probe.y, row.probe.radius,
            row.frame, row.shot, row.pixels, row.before_luma, row.after_luma, row.change,
            *row.before_rgb, *row.after_rgb,
        ))
    _replace_bytes(path, stream.getvalue().encode("utf-8-sig"))


class ProbeChart(tk.Canvas):
    def __init__(self, parent, select):
        super().__init__(parent, width=530, height=180, background="#172532", highlightthickness=0)
        self.records = ()
        self.style = Display.BOTH
        self.select = select
        self.axes = None
        self.bind("<Configure>", self.draw)
        self.bind("<Button-1>", self.seek)

    def load(self, records, display):
        self.records = records
        self.style = display
        self.draw()

    def header(self, message):
        self.create_text(18, 10, anchor="nw", fill="#dae9ed", text=message)

    def domain(self):
        frames = [row.frame for row in self.records]
        if self.style is Display.CHANGE:
            radius = max(abs(row.change) for row in self.records)
            lower, upper = -max(radius, 1), max(radius, 1)
        else:
            lower, upper = 0, 255
        return frames[0], frames[-1], lower, upper

    def prepare(self):
        self.delete("all")
        self.axes = None
        if not self.records:
            self.header("There are no probe readings for the selected point.")
            return None
        width, height = self.winfo_width(), self.winfo_height()
        if width < 130 or height < 105:
            return None
        origin_x, right, top, bottom = 64, width - 16, 31, height - 21
        return origin_x, right, top, bottom

    def draw(self, event=None):
        box = self.prepare()
        if box is None:
            return
        origin, right, top, bottom = box
        first, last, lower, upper = self.domain()
        self.axes = (origin, right, first, last)
        def px(frame):
            return origin + (frame - first) * (right - origin) / max(1, last - first)

        def py(value):
            return bottom - (value - lower) * (bottom - top) / (upper - lower)

        self.header(self.records[0].probe.name + " · " + self.style.value)
        for value in (lower, (lower + upper) / 2, upper):
            y = py(value)
            self.create_line(origin, y, right, y, fill="#41586b")
            self.create_text(origin - 6, y, text=f"{value:.1f}", anchor="e", fill="#d5e4ee")
        for frame in sorted(set((first, last))):
            self.create_text(px(frame), bottom + 6, anchor="n", text=str(frame), fill="#d5e4ee")
        lines = (
            (("change", "#ffd188"),) if self.style is Display.CHANGE else
            (("before_luma", "#88acf7"), ("after_luma", "#7ce2b0"))
        )
        for feature, tone in lines:
            points = [(px(row.frame), py(getattr(row, feature))) for row in self.records]
            if len(points) > 1:
                self.create_line(*(position for xy in points for position in xy), fill=tone, width=2)
            for x, y in points:
                self.create_oval(x-2, y-2, x+2, y+2, fill=tone, outline="")

    def seek(self, event):
        if self.axes:
            origin, right, first, last = self.axes
            value = first + (event.x - origin) / (right - origin) * (last - first)
            matched = min(self.records, key=lambda row: (abs(row.frame - value), row.frame))
            self.select(matched.frame)


class ProbePanel(ttk.Frame):
    def __init__(self, parent, get_inspector, current, get_span, inspect, notify):
        super().__init__(parent, padding=8)
        self.get_inspector = get_inspector
        self.current = current
        self.get_span = get_span
        self.inspect = inspect
        self.notify = notify
        self.route = Route()
        self.result = None

        ribbon = ttk.Frame(self)
        ribbon.pack(fill="x")
        self.name = tk.StringVar()
        self.x = tk.StringVar(value="0")
        self.y = tk.StringVar(value="0")
        self.radius = tk.StringVar(value="0")
        for label, var, size in (("Point", self.name, 15), ("Column", self.x, 5), ("Row", self.y, 5),
                                 ("Radius", self.radius, 5)):
            ttk.Label(ribbon, text=label).pack(side="left", padx=(5, 2))
            ttk.Entry(ribbon, textvariable=var, width=size).pack(side="left")
        ttk.Button(ribbon, text="Use picture cursor", command=self.from_picture).pack(side="left", padx=4)
        ttk.Button(ribbon, text="Add point", command=self.add).pack(side="left")
        ttk.Button(ribbon, text="Replace", command=self.replace).pack(side="left", padx=4)
        self.spot = ttk.Treeview(self, columns=("name", "x", "y", "radius"), show="headings",
                                 selectmode="browse", height=4)
        for key, caption, width in (("name", "Probe", 180), ("x", "Column", 60), ("y", "Row", 60),
                                    ("radius", "Patch radius", 85)):
            self.spot.heading(key, text=caption)
            self.spot.column(key, width=width, stretch=key == "name")
        self.spot.pack(fill="x", pady=7)
        self.spot.bind("<<TreeviewSelect>>", self.chosen)
        row = ttk.Frame(self)
        row.pack(fill="x")
        ttk.Button(row, text="Remove point", command=self.remove).pack(side="left")
        self.measure_button = ttk.Button(row, text="Measure selected range", command=self.run)
        self.measure_button.pack(side="left", padx=4)
        self.csv_button = ttk.Button(row, text="Probe CSV…", command=self.export)
        self.csv_button.pack(side="left")
        self.csv_button.state(["disabled"])
        self.display = tk.StringVar(value=Display.BOTH.value)
        list_mode = ttk.Combobox(row, textvariable=self.display, values=tuple(item.value for item in Display),
                                state="readonly", width=20)
        list_mode.pack(side="right")
        list_mode.bind("<<ComboboxSelected>>", self.results)
        self.chart = ProbeChart(self, self.inspect_reading)
        self.chart.pack(fill="both", expand=True, pady=7)
        self.explanation = ttk.Label(self, text="Use a range from the Range checks tab.")
        self.explanation.pack(anchor="w")

    def inspect_reading(self, frame):
        if self.result:
            self.inspect(frame, self.result[0])

    def from_picture(self):
        x, y, radius = self.current()
        self.x.set(x)
        self.y.set(y)
        self.radius.set(radius)

    def form(self):
        try:
            return Probe(self.name.get().strip(), int(self.x.get()), int(self.y.get()), int(self.radius.get()))
        except ValueError as error:
            raise ValueError("Enter whole column, row, and radius values.") from error

    def selection(self):
        chosen = self.spot.selection()
        return int(chosen[0]) if chosen else None

    def changed(self, index):
        self.result = None
        self.csv_button.state(["disabled"])
        self.spot.delete(*self.spot.get_children())
        for i, item in enumerate(self.route.items):
            self.spot.insert("", "end", iid=str(i), values=(item.name, item.x, item.y, item.radius))
        if index is not None and self.spot.exists(str(index)):
            self.spot.selection_set(str(index))
        self.results()

    def edit(self, operation):
        try:
            self.changed(operation())
        except ValueError as error:
            self.notify(str(error), True)

    def add(self):
        def operation():
            self.route.add(self.form())
            return len(self.route.items) - 1
        self.edit(operation)

    def require_index(self):
        index = self.selection()
        if index is None:
            raise ValueError("Select a probe first.")
        return index

    def replace(self):
        def operation():
            index = self.require_index()
            self.route.replace(index, self.form())
            return index
        self.edit(operation)

    def remove(self):
        def operation():
            index = self.require_index()
            self.route.remove(index)
            return max(0, index - 1)
        self.edit(operation)

    def chosen(self, event=None):
        index = self.selection()
        if index is not None:
            item = self.route.items[index]
            self.name.set(item.name)
            self.x.set(item.x)
            self.y.set(item.y)
            self.radius.set(item.radius)
        self.results()

    def run(self):
        try:
            inspector, span = self.get_inspector(), self.get_span()
            measured = tuple(self.route.measure(inspector, span))
            self.result = inspector, span, measured
            self.csv_button.state(["!disabled"])
            self.results()
            self.notify("Measured " + str(len(measured)) + " positions in the selected range.")
        except (ValueError, OSError) as error:
            self.notify(str(error), True)

    def results(self, event=None):
        index = self.selection()
        if index is None or not self.result:
            self.chart.load((), Display(self.display.get()))
            self.explanation.config(text="Choose a probe and measure the range. Click the plot to return to a sampled frame.")
            return
        inspector, span, measured = self.result
        rows = for_probe(measured, self.route.items[index])
        self.chart.load(rows, Display(self.display.get()))
        extremes = find_extremes(rows)
        if extremes:
            least, most = extremes
            self.explanation.config(text=f"{inspector.look.label} · {span.first}–{span.last} · "
                                    f"change {least.change:+.2f} at {least.frame}, {most.change:+.2f} at {most.frame}. "
                                    "Blue trace is assembled, green is the proof look.")

    def export(self):
        if not self.result:
            return
        path = filedialog.asksaveasfilename(parent=self, title="Save measured probe route",
                                            defaultextension=".csv", filetypes=[("CSV", "*.csv")])
        if path:
            try:
                probe_csv(path, *self.result)
                self.notify("Saved measured probe positions.")
            except (ValueError, OSError) as error:
                self.notify(str(error), True)

