import tkinter as tk
from tkinter import ttk

from ..inspection.scopes import CHANNELS, histogram_bins, percentile

BG = "#13202b"
GRID = "#354759"
INK = "#deedf3"
PALETTE = {"red": "#ff7674", "green": "#73e8aa", "blue": "#8eb6ff", "luma": "#fff2c9"}


class ScopeDisplay(ttk.Frame):
    def __init__(self, parent):
        super().__init__(parent)
        self.mode = tk.StringVar(value="Histogram")
        self.channel = tk.StringVar(value="luma")
        self.side = tk.StringVar(value="Proof")
        self.picture = None

        controls = ttk.Frame(self)
        controls.pack(fill="x", pady=(0, 5))
        for label, variable, choices, width in (
            ("Plot", self.mode, ("Histogram", "Waveform"), 12),
            ("Channel", self.channel, CHANNELS, 9),
            ("Picture", self.side, ("Proof", "Original"), 10),
        ):
            ttk.Label(controls, text=label).pack(side="left", padx=(0, 5))
            combo = ttk.Combobox(controls, state="readonly", textvariable=variable, values=choices, width=width)
            combo.pack(side="left", padx=(0, 10))
            combo.bind("<<ComboboxSelected>>", self.refresh)

        self.canvas = tk.Canvas(self, width=460, height=193, background=BG, highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<Configure>", self.refresh)
        self.detail = ttk.Label(self, text="Select a programme frame.")
        self.detail.pack(anchor="w", pady=(5, 0))

    def set_picture(self, picture):
        self.picture = picture
        self.refresh()

    def _limits(self, left, top, right, bottom, for_waveform):
        width, height = right - left, bottom - top
        if for_waveform:
            bands = (0, self.picture.limits.low, self.picture.limits.high, 255)
            for value in sorted(set(bands)):
                y = bottom - value * height / 255
                self.canvas.create_line(left, y, right, y, fill=GRID, dash=(3, 3) if value not in (0, 255) else "")
                self.canvas.create_text(left - 4, y, fill=INK, anchor="e", text=str(value))
        else:
            for value in (0, 64, 128, 192, 255):
                x = left + value * width / 255
                self.canvas.create_line(x, top, x, bottom, fill=GRID)
                self.canvas.create_text(x, bottom + 7, fill=INK, anchor="n", text=str(value))
        self.canvas.create_rectangle(left, top, right, bottom, outline=GRID)

    def refresh(self, event=None):
        if not self.picture:
            return
        canvas = self.canvas
        width, height = canvas.winfo_width(), canvas.winfo_height()
        if width <= 4 or height <= 4:
            return
        c = self.picture.second if self.side.get() == "Proof" else self.picture.first
        canvas.delete("all")
        x0, y0, x1, y1 = 36, 12, width - 15, height - 24
        if self.mode.get() == "Waveform":
            self._limits(x0, y0, x1, y1, True)
            self._waveform(c.waveform, x0, y0, x1, y1)
            self.detail.config(text="Waveform uses luma. Horizontal position follows the actual assembled image.")
        else:
            self._limits(x0, y0, x1, y1, False)
            channel = self.channel.get()
            self._histogram(c.histograms[channel], channel, x0, y0, x1, y1)
            p5, p50, p95 = (percentile(c.histograms[channel], n) for n in (5, 50, 95))
            self.detail.config(text=f"{channel.capitalize()} percentiles: 5% = {p5} · median = {p50} · 95% = {p95}")

    def _histogram(self, plot, channel, left, top, right, bottom):
        sizes = histogram_bins(plot)
        peak = max(sizes)
        bar = (right - left) / len(sizes)
        for i, count in enumerate(sizes):
            if not count:
                continue
            x = left + bar * i
            y = bottom - count * (bottom - top) / peak
            self.canvas.create_rectangle(x + 1, y, x + bar - 1, bottom, fill=PALETTE[channel], outline="")

    def _waveform(self, plot, left, top, right, bottom):
        scale_x = (right - left) / len(plot)
        scale_y = (bottom - top) / 255
        tones = ("#3b5962", "#6aa1a2", "#a6ebd8")
        for x, column in enumerate(plot):
            for value, count in enumerate(column):
                if not count:
                    continue
                category = 0 if count < 4 else 1 if count < 14 else 2
                point_x = left + (x + .5) * scale_x
                point_y = bottom - value * scale_y
                self.canvas.create_line(point_x - 1, point_y, point_x + 2, point_y, fill=tones[category])

