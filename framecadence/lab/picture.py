import tkinter as tk
from tkinter import ttk

from ..pixels import ppm
from ..project import RASTER_HEIGHT as HEIGHT, RASTER_WIDTH as WIDTH

MODES = {"Assembled": "source", "Proof look": "proof", "Limit mask": "heat"}


def rgb_photo(widget, raster, zoom=1):
    image = tk.PhotoImage(data=ppm(raster), format="PPM", master=widget)
    return image.zoom(zoom, zoom) if zoom > 1 else image


class PairView(ttk.Frame):
    def __init__(self, parent):
        super().__init__(parent)
        self.picture = None
        self.photo = {}
        self.x = 0
        self.y = 0
        self.mode = tk.StringVar(value="Proof look")
        self.radius = tk.StringVar(value="0")
        band = ttk.Frame(self)
        band.pack(fill="x")
        ttk.Label(band, text="Right image").pack(side="left")
        dropdown = ttk.Combobox(band, textvariable=self.mode, values=tuple(MODES), state="readonly", width=14)
        dropdown.pack(side="left", padx=6)
        dropdown.bind("<<ComboboxSelected>>", self.refresh)
        ttk.Label(band, text="Probe radius").pack(side="left", padx=(8, 0))
        spin = ttk.Spinbox(band, textvariable=self.radius, from_=0, to=10, width=4)
        spin.pack(side="left", padx=5)
        spin.bind("<Return>", self.readout)
        spin.configure(command=self.readout)

        row = ttk.Frame(self)
        row.pack(fill="x", pady=6)
        self.canvases = {}
        for i, (key, title) in enumerate((("source", "Assembled programme"), ("right", "View after adjustment"))):
            base = ttk.LabelFrame(row, text=title)
            base.grid(row=0, column=i, sticky="nsew", padx=(0, 6))
            canvas = tk.Canvas(base, width=WIDTH, height=HEIGHT, borderwidth=0, highlightthickness=0)
            canvas.pack()
            canvas.bind("<Button-1>", self.select)
            canvas.bind("<KeyPress>", self.move_probe)
            canvas.configure(takefocus=True)
            self.canvases[key] = canvas

        self.identity = ttk.Label(self)
        self.identity.pack(anchor="w")
        self.patch = ttk.Label(self)
        self.patch.pack(anchor="w", pady=(2, 0))
        self.legend = ttk.Label(self, text="Mask: blue below luma floor, orange above ceiling, yellow for colour spread.")
        self.legend.pack(anchor="w", pady=(4, 7))

    def set_picture(self, picture):
        self.picture = picture
        ref = picture.reference
        self.identity.config(text=f"Programme {ref['program_frame']} · {ref['shot']} · {ref['reel']} film {ref['source_frame']}")
        self.refresh()

    def select(self, event):
        if self.picture:
            self.x = min(WIDTH - 1, max(event.x, 0))
            self.y = min(HEIGHT - 1, max(event.y, 0))
            event.widget.focus_set()
            self.readout()

    def move_probe(self, event):
        moves = {"Left": (-1, 0), "Right": (1, 0), "Up": (0, -1), "Down": (0, 1)}
        if event.keysym not in moves or self.picture is None:
            return None
        dx, dy = moves[event.keysym]
        self.x = min(WIDTH - 1, max(0, self.x + dx))
        self.y = min(HEIGHT - 1, max(0, self.y + dy))
        self.readout()
        return "break"

    def refresh(self, event=None):
        if not self.picture:
            return
        live = self.mode.get()
        for key, mode in (("source", "source"), ("right", MODES[live])):
            canvas = self.canvases[key]
            canvas.delete("all")
            self.photo[key] = rgb_photo(canvas, self.picture.raster(mode))
            canvas.create_image(0, 0, anchor="nw", image=self.photo[key])
        self.readout()

    def readout(self, event=None):
        if not self.picture:
            return
        try:
            before, after = self.picture.patch(self.x, self.y, int(self.radius.get()))
        except ValueError as error:
            self.patch.config(text=str(error))
            return
        x0, y0, x1, y1 = before["rect"]
        for canvas in self.canvases.values():
            canvas.delete("probe")
            canvas.create_rectangle(x0, y0, max(x0 + 2, x1), max(y0 + 2, y1),
                                    outline="#ffffff", width=1, tags="probe")
            canvas.create_line(self.x - 5, self.y, self.x + 5, self.y, fill="#e46b35", tags="probe")
            canvas.create_line(self.x, self.y - 5, self.x, self.y + 5, fill="#e46b35", tags="probe")
        self.patch.config(text=(f"Probe ({self.x}, {self.y}) · {before['size']} px · "
                                f"mean RGB {before['mean']} → {after['mean']}"))

