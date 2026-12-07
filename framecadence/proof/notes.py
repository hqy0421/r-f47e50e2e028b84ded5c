from dataclasses import asdict, dataclass, replace
from datetime import datetime, timezone
import json
from pathlib import Path

from ..exchange import _replace_bytes, json_bytes
from ..inspection.session import project_key

BOOK_SCHEMA = "framecadence.proof-notes/1"
MAX_NOTES = 150
FLAGS = ("exposure", "colour", "follow-up")


@dataclass(frozen=True)
class Note:
    frame: int
    label: str
    category: str
    written: str
    done: bool = False

    def checked(self, length):
        if type(self.frame) is not int or not 0 <= self.frame < length:
            raise ValueError("The note frame is outside the programme.")
        if type(self.label) is not str or not 1 <= len(self.label.strip()) <= 240:
            raise ValueError("Write a note of 1 to 240 characters.")
        if any(ord(char) < 32 and char not in "\n\t" for char in self.label):
            raise ValueError("The note contains an unsupported control character.")
        if self.category not in FLAGS:
            raise ValueError("Choose a valid review category.")
        if type(self.done) is not bool or type(self.written) is not str:
            raise ValueError("Invalid note state.")
        try:
            stamp = datetime.fromisoformat(self.written)
            if stamp.tzinfo is None or stamp.utcoffset() is None:
                raise ValueError()
        except ValueError as error:
            raise ValueError("The note timestamp needs a timezone.") from error
        return self

    @classmethod
    def from_fields(cls, frame, text, category):
        return cls(frame, text.strip(), category, datetime.now(timezone.utc).isoformat(timespec="seconds"))


@dataclass(frozen=True)
class Notes:
    project: str
    length: int
    notes: tuple[Note, ...] = ()

    @classmethod
    def for_project(cls, project):
        return cls(project_key(project), project.length)

    def checked(self, project):
        if self.project != project_key(project) or self.length != project.length:
            raise ValueError("These notes belong to a different saved programme.")
        if len(self.notes) > MAX_NOTES:
            raise ValueError(f"Keep up to {MAX_NOTES} proof notes per programme.")
        for note in self.notes:
            note.checked(self.length)
        return self

    def append(self, note):
        if len(self.notes) >= MAX_NOTES:
            raise ValueError(f"Keep up to {MAX_NOTES} proof notes per programme.")
        return replace(self, notes=(*self.notes, note.checked(self.length)))

    def toggle(self, index):
        if type(index) is not int or not 0 <= index < len(self.notes):
            raise ValueError("Select a note to update.")
        edited = replace(self.notes[index], done=not self.notes[index].done)
        return replace(self, notes=(*self.notes[:index], edited, *self.notes[index+1:]))

    def visible(self, category, state, frame=None):
        for i, note in enumerate(self.notes):
            if category and note.category != category:
                continue
            if frame is not None and note.frame != frame:
                continue
            if state == "open" and note.done or state == "resolved" and not note.done:
                continue
            yield i, note

    def encode(self):
        return {"schema": BOOK_SCHEMA, "project": self.project, "length": self.length,
                "notes": [asdict(note) for note in self.notes]}

    @classmethod
    def decode(cls, data, project):
        if type(data) is not dict or data.get("schema") != BOOK_SCHEMA:
            raise ValueError("The file is not a FrameCadence proof notebook.")
        if not isinstance(data.get("notes"), list) or len(data["notes"]) > MAX_NOTES:
            raise ValueError("The note list is invalid.")
        try:
            return cls(data["project"], data["length"], tuple(Note(**item) for item in data["notes"])).checked(project)
        except (KeyError, TypeError) as error:
            raise ValueError("The proof notebook is incomplete.") from error


def save_notes(path, book, project):
    _replace_bytes(path, json_bytes(book.checked(project).encode()))


def load_notes(path, project):
    with Path(path).open("rb") as stream:
        raw = stream.read(256 * 1024 + 1)
    if len(raw) > 256 * 1024:
        raise ValueError("The proof notebook is too large.")
    return Notes.decode(json.loads(raw), project)

