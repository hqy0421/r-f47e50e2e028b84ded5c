import tkinter as tk
from tkinter import ttk

from .picture import rgb_photo


class ArchiveWindow:
    def __init__(self, parent, proof):
        self.proof = proof
        self.index = 0
        self.window = tk.Toplevel(parent)
        self.window.title("FrameCadence · Portable colour proof")
        self.photo = []
        content = ttk.Frame(self.window, padding=12)
        content.pack(fill="both", expand=True)
        ttk.Label(content, text=proof.title, font=("TkDefaultFont", 14, "bold")).pack(anchor="w")
        ttk.Label(content, text=f"{proof.look.label} · programme {proof.project[:12]}").pack(anchor="w")
        self.meta = ttk.Label(content)
        self.meta.pack(anchor="w", pady=5)

        controller = ttk.Frame(content)
        controller.pack(fill="x", pady=5)
        self.prior = ttk.Button(controller, text="Previous", command=lambda: self.show(self.index - 1))
        self.prior.pack(side="left")
        self.next = ttk.Button(controller, text="Next", command=lambda: self.show(self.index + 1))
        self.next.pack(side="left", padx=3)
        self.frame = ttk.Combobox(controller, state="readonly", width=12,
                        values=[row.number for row in proof.frames])
        self.frame.pack(side="left", padx=10)
        self.frame.bind("<<ComboboxSelected>>", lambda event: self.show(self.frame.current()))
        self.window.bind("<Alt-Left>", lambda event: self.show(self.index - 1))
        self.window.bind("<Alt-Right>", lambda event: self.show(self.index + 1))

        strip = ttk.Frame(content)
        strip.pack(fill="x")
        self.images = []
        for i, caption in enumerate(("Assembled", "Proof look")):
            box = ttk.LabelFrame(strip, text=caption)
            box.grid(row=0, column=i, padx=(0, 7))
            image = ttk.Label(box)
            image.pack()
            self.images.append(image)
        self.counts = ttk.Label(content)
        self.counts.pack(anchor="w", pady=(7, 4))
        self.footage = ttk.Label(content)
        self.footage.pack(anchor="w")
        self.show(0)

    def show(self, index):
        if not 0 <= index < len(self.proof.frames):
            return
        self.index = index
        self.frame.current(index)
        self.prior.state(["disabled"] if index == 0 else ["!disabled"])
        self.next.state(["disabled"] if index + 1 == len(self.proof.frames) else ["!disabled"])
        frame = self.proof.frames[index]
        self.meta.config(text=f"Programme frame {frame.number} · {frame.record['shot']} · {frame.record['reel']}")
        self.photo = [rgb_photo(self.window, picture) for picture in (frame.original, frame.proof)]
        for picture, icon in zip(self.images, self.photo):
            picture.configure(image=icon)
        def range_text(row):
            return f"luma {row['luma_min']}–{row['luma_max']}, excursions {row['under'] + row['over']}"
        self.counts.config(text=f"Assembled {range_text(frame.before)} · Proof {range_text(frame.after)}")
        self.footage.config(text=f"Native film frame {frame.record['source_frame']} · "
                                 f"inspection limits {self.proof.limits.low}–{self.proof.limits.high}")

