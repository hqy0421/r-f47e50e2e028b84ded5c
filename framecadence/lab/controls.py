import json
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, ttk

from ..colour.look import Levels, Look, RGB, default_looks
from ..exchange import _replace_bytes, json_bytes
from ..inspection.scopes import Limits
from ..proof.settings import Setup, load_setup, save_setup

FIELDS = (
    ("floor", "Black", "0", "254"),
    ("ceiling", "White", "1", "255"),
    ("gamma", "Midtone exponent ×100", "25", "400"),
    ("trim", "Output trim", "-48", "48"),
)


class LevelEditor(ttk.Frame):
    def __init__(self, parent, apply, notify):
        super().__init__(parent)
        self.apply = apply
        self.notify = notify
        self.presets = {item.label: item for item in default_looks()}
        self.fields = {key: {} for key in RGB}
        self.limit_vars = {}
        self.name = tk.StringVar(value="Neutral proof")
        self.saturation = tk.StringVar(value="100")

        top = ttk.Frame(self)
        top.pack(fill="x", pady=(0, 8))
        ttk.Label(top, text="Start from").grid(row=0, column=0, sticky="w", padx=(0, 5))
        self.preset = ttk.Combobox(top, state="readonly", values=tuple(self.presets), width=25)
        self.preset.current(0)
        self.preset.grid(row=0, column=1, sticky="w")
        self.preset.bind("<<ComboboxSelected>>", self.on_preset)
        ttk.Label(top, text="Look name").grid(row=1, column=0, sticky="w", pady=(5, 0))
        self.name_widget = ttk.Entry(top, textvariable=self.name, width=28)
        self.name_widget.grid(row=1, column=1, sticky="ew", pady=(5, 0))
        top.columnconfigure(1, weight=1)

        colors = ttk.LabelFrame(self, text="Channel levels")
        colors.pack(fill="x")
        for column, key in enumerate(RGB, 1):
            ttk.Label(colors, text=key.capitalize()).grid(row=0, column=column, sticky="ew", padx=4)
        for i, (key, label, low, high) in enumerate(FIELDS, 1):
            ttk.Label(colors, text=label).grid(row=i, column=0, sticky="w")
            for col, channel in enumerate(RGB, 1):
                var = tk.StringVar()
                self.fields[channel][key] = var
                spin = ttk.Spinbox(colors, textvariable=var, from_=low, to=high, width=6)
                spin.grid(row=i, column=col, padx=3, pady=2)
                spin.bind("<Return>", self.commit)

        common = ttk.LabelFrame(self, text="Colour and inspection limits")
        common.pack(fill="x", pady=5)
        self._spin(common, 0, "Saturation %", self.saturation, 0, 200)
        for i, (key, label, low, high) in enumerate((
            ("low", "Luma floor", 0, 254), ("high", "Luma ceiling", 1, 255),
            ("spread", "RGB spread maximum", 0, 255),
        ), 1):
            var = tk.StringVar()
            self.limit_vars[key] = var
            self._spin(common, i, label, var, low, high)

        actions = ttk.Frame(self)
        actions.pack(fill="x", pady=(4, 0))
        for text, command in (
            ("Apply proof look", self.commit), ("Load look…", self.load), ("Save look…", self.save),
        ):
            ttk.Button(actions, text=text, command=command).pack(side="left", padx=(0, 3))

        setup = ttk.Frame(self)
        setup.pack(fill="x", pady=(4, 0))
        ttk.Button(setup, text="Load look and limits…", command=self.open_setup).pack(side="left")
        ttk.Button(setup, text="Save look and limits…", command=self.export_setup).pack(side="left", padx=3)
        self.setup_description = ttk.Label(self, wraplength=285)
        self.setup_description.pack(anchor="w", pady=(4, 0))

    def open_setup(self):
        path = filedialog.askopenfilename(parent=self, title="Read a proof setup",
                                          filetypes=[("Setup JSON", "*.json")])
        if path:
            self.open_setup_path(path)

    def open_setup_path(self, path):
        try:
            setup = load_setup(path, self.current_limits())
            self.fill(setup.look, setup.limits)
            self.apply(setup.look, setup.limits)
            self.setup_description.configure(text=setup.description())
        except (OSError, ValueError) as error:
            self.notify(str(error), True)

    def export_setup(self):
        look, limits = self.read(), self.current_limits()
        if not look or not limits:
            return
        path = filedialog.asksaveasfilename(parent=self, title="Save look and inspection limits",
                                            defaultextension=".json", filetypes=[("Setup JSON", "*.json")])
        if path:
            self.export_setup_path(path, Setup(look, limits))

    def export_setup_path(self, path, setup):
        try:
            save_setup(path, setup)
            self.setup_description.configure(text=setup.description())
            self.notify("Saved the complete look and limits setup.")
            return True
        except (OSError, ValueError) as error:
            self.notify(str(error), True)
            return False

    def _spin(self, parent, row, label, variable, low, high):
        ttk.Label(parent, text=label).grid(row=row, column=0, sticky="w")
        spin = ttk.Spinbox(parent, textvariable=variable, from_=low, to=high, width=7)
        spin.grid(row=row, column=1, padx=8, pady=2, sticky="w")
        spin.bind("<Return>", self.commit)

    def fill(self, look, limits, preset=None):
        if preset:
            self.preset.set(preset)
        self.name.set(look.label)
        self.saturation.set(look.saturation)
        for field, var in self.limit_vars.items():
            var.set(getattr(limits, field))
        for channel, fields in self.fields.items():
            values = getattr(look, channel)
            for field, var in fields.items():
                var.set(getattr(values, field))

    def on_preset(self, event=None):
        look = self.presets[self.preset.get()]
        limits = self.current_limits()
        if limits:
            self.fill(look, limits)

    def current_limits(self):
        try:
            return Limits(**{key: int(var.get()) for key, var in self.limit_vars.items()}).checked()
        except ValueError as error:
            self.notify(str(error), True)
            return None

    def read(self):
        try:
            variants = {key: Levels(**{field: int(var.get()) for field, var in fields.items()})
                        for key, fields in self.fields.items()}
            return Look(self.name.get().strip(), saturation=int(self.saturation.get()), **variants).checked()
        except ValueError as error:
            self.notify(str(error), True)
            return None

    def commit(self, event=None):
        look, limits = self.read(), self.current_limits()
        if look and limits:
            self.apply(look, limits)

    def load(self):
        path = filedialog.askopenfilename(parent=self, title="Load a proof look",
                                          filetypes=[("Look JSON", "*.json")])
        if path:
            self.load_path(path)

    def load_path(self, path):
        try:
            with Path(path).open("rb") as stream:
                raw = stream.read(32 * 1024 + 1)
            if len(raw) > 32 * 1024:
                raise ValueError("The look file is too large.")
            look = Look.decode(json.loads(raw))
            limits = self.current_limits()
            if limits:
                self.fill(look, limits, preset=look.label)
                self.notify("Loaded look controls. Apply to refresh the proof.")
            return look if limits else None
        except (ValueError, OSError) as error:
            self.notify(str(error), True)
            return None

    def save(self):
        path = filedialog.asksaveasfilename(parent=self, title="Save a proof look",
                                            defaultextension=".json", filetypes=[("Look JSON", "*.json")])
        if path:
            self.save_path(path)

    def save_path(self, path):
        look = self.read()
        if look is None:
            return False
        try:
            _replace_bytes(path, json_bytes(look.encode()))
            self.notify("Saved look controls.")
            return True
        except OSError as error:
            self.notify(str(error), True)
            return False

