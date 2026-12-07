import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from ..proof.notes import FLAGS, Note, Notes, load_notes, save_notes


class NotesPanel(ttk.Frame):
    def __init__(self, parent, project, cursor, go, notify):
        super().__init__(parent, padding=8)
        self.project, self.cursor, self.go, self.notify = project, cursor, go, notify
        self.book = Notes.for_project(project)
        self.dirty = False

        head = ttk.Frame(self)
        head.pack(fill="x")
        self.category = tk.StringVar(value=FLAGS[0])
        ttk.Label(head, text="Category").pack(side="left")
        ttk.Combobox(head, state="readonly", textvariable=self.category,
                      values=FLAGS, width=12).pack(side="left", padx=(4, 8))
        self.text = tk.StringVar()
        entry = ttk.Entry(head, textvariable=self.text)
        entry.pack(side="left", fill="x", expand=True)
        entry.bind("<Return>", self.add)
        ttk.Button(head, text="Note this frame", command=self.add).pack(side="left", padx=(5, 0))
        self.label = ttk.Label(self)
        self.label.pack(anchor="w", pady=(8, 3))

        actions = ttk.Frame(self)
        actions.pack(fill="x", pady=(0, 7))
        self.filter_category = tk.StringVar()
        self.filter_state = tk.StringVar(value="any")
        self.only_cursor = tk.BooleanVar()
        ttk.Label(actions, text="Filter").pack(side="left")
        for var, values in ((self.filter_category, ("", *FLAGS)), (self.filter_state, ("any", "open", "resolved"))):
            combo = ttk.Combobox(actions, state="readonly", textvariable=var, values=values, width=10)
            combo.pack(side="left", padx=4)
            combo.bind("<<ComboboxSelected>>", self.draw)
        ttk.Checkbutton(actions, text="Current frame", variable=self.only_cursor,
                        command=self.draw).pack(side="left", padx=5)
        ttk.Button(actions, text="Toggle resolved", command=self.toggle).pack(side="right")
        ttk.Button(actions, text="Open notebook…", command=self.open).pack(side="right", padx=3)
        ttk.Button(actions, text="Save notebook…", command=self.save).pack(side="right")
        units = ttk.Frame(self)
        units.pack(fill="both", expand=True)
        self.table = ttk.Treeview(units, columns=("frame", "category", "state", "note"),
                                  show="headings", selectmode="browse", height=10)
        for column, heading, width in (("frame", "Frame", 80), ("category", "Category", 85),
                                        ("state", "State", 80), ("note", "Review note", 322)):
            self.table.heading(column, text=heading)
            self.table.column(column, width=width, stretch=column == "note")
        bar = ttk.Scrollbar(units, command=self.table.yview)
        self.table.configure(yscrollcommand=bar.set)
        self.table.pack(side="left", fill="both", expand=True)
        bar.pack(side="right", fill="y")
        self.table.bind("<Double-1>", self.open_selected)
        self.table.bind("<Return>", self.open_selected)
        self.table.bind("<<TreeviewSelect>>", self.show_selected)
        self.full = ttk.Label(self, wraplength=710)
        self.full.pack(anchor="w", pady=5)
        self.draw()

    def draw(self, event=None):
        current = self.table.selection()
        self.table.delete(*self.table.get_children())
        chosen = self.cursor() if self.only_cursor.get() else None
        visible = self.book.visible(self.filter_category.get(), self.filter_state.get(), chosen)
        for index, note in visible:
            self.table.insert("", "end", iid=str(index), values=(
                note.frame, note.category, "resolved" if note.done else "open", note.label,
            ))
        if current and self.table.exists(current[0]):
            self.table.selection_set(current[0])
        self.label.config(text=f"Proof notes for programme {self.project.title} · {len(self.book.notes)} recorded")
        self.show_selected()

    def show_selected(self, event=None):
        values = self.table.selection()
        if not values:
            self.full.config(text="")
        else:
            note = self.book.notes[int(values[0])]
            self.full.config(text=f"{note.written} · {note.label}")

    def cursor_changed(self):
        if self.only_cursor.get():
            self.draw()

    def add(self, event=None):
        try:
            note = Note.from_fields(self.cursor(), self.text.get(), self.category.get())
            self.book = self.book.append(note)
        except ValueError as error:
            self.notify(str(error), True)
            return
        self.text.set("")
        self.dirty = True
        self.draw()
        self.notify(f"Note recorded at programme frame {note.frame}.")

    def toggle(self):
        chosen = self.table.selection()
        if not chosen:
            self.notify("Select a review note.", True)
            return
        self.book = self.book.toggle(int(chosen[0]))
        self.dirty = True
        self.draw()
        self.notify("Updated selected note.")

    def open_selected(self, event=None):
        chosen = self.table.selection()
        if chosen:
            self.go(self.book.notes[int(chosen[0])].frame)

    def confirm_discard(self):
        return not self.dirty or messagebox.askokcancel("Unsaved notebook",
                    "Discard changes to this proof notebook?", parent=self)

    def open(self):
        if not self.confirm_discard():
            return
        path = filedialog.askopenfilename(parent=self, title="Open proof notebook",
                                          filetypes=[("Notebook JSON", "*.json")])
        if path:
            self.open_path(path)

    def open_path(self, path):
        try:
            incoming = load_notes(path, self.project)
        except (OSError, ValueError) as error:
            self.notify(str(error), True)
            return
        self.book = incoming
        self.dirty = False
        self.draw()
        self.notify("Opened notes for this programme revision.")

    def save(self):
        path = filedialog.asksaveasfilename(parent=self, title="Save proof notebook",
                                            defaultextension=".json", filetypes=[("Notebook JSON", "*.json")])
        if path:
            self.save_path(path)

    def save_path(self, path):
        try:
            save_notes(path, self.book, self.project)
        except (OSError, ValueError) as error:
            self.notify(str(error), True)
            return
        self.dirty = False
        self.notify("Saved notes for this programme revision.")

