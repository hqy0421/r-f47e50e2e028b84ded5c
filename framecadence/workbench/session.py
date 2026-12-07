"""Working edit, inspection cursor and file-operation transactions."""

from ..media.exchange import export_reference, load_project, save_project
from ..conform.mapping import Timeline
from ..conform.project import put_shot, roll_cut, split_shot, update_reel, validate


class Session:
    def __init__(self, project):
        self.project = validate(project)
        self.timeline = Timeline(project)
        self.cursor = 0
        self.source_frame = self.sample.frame
        self.dirty = False

    @property
    def sample(self):
        return self.timeline.sample(self.cursor)

    def seek(self, frame):
        self.cursor = min(max(0, frame), self.project.length - 1)
        self.source_frame = self.sample.frame

    def step_source(self, delta):
        reel = self.project.reel(self.sample.reel_id)
        self.source_frame = min(max(0, self.source_frame + delta), reel.frames - 1)

    def seek_cut(self, direction):
        if direction > 0:
            destination = next((cut for cut in self.timeline.cuts if cut > self.cursor),
                               self.project.length - 1)
        else:
            destination = next((cut for cut in reversed(self.timeline.cuts) if cut < self.cursor), 0)
        self.seek(destination)

    def _commit(self, project, cursor):
        timeline = Timeline(project)
        self.project, self.timeline = project, timeline
        self.seek(cursor)
        self.dirty = True

    def write_shot(self, shot):
        candidate = put_shot(self.project, shot)
        start = Timeline(candidate).by_shot[shot.id]
        self._commit(candidate, start)

    def write_reel(self, reel):
        candidate = update_reel(self.project, reel)
        self._commit(candidate, self.cursor)

    def roll(self, left_id, delta):
        candidate = roll_cut(self.project, left_id, delta)
        start = self.timeline.by_shot[left_id]
        self._commit(candidate, start + candidate.shot(left_id).length)

    def split_at_cursor(self):
        """Split the shot under the cursor; the right half starts at this frame.

        Splitting on the shot's first frame (or beyond its last) is refused, so
        the working edit, the timeline and the current position stay untouched.
        """
        sample = self.sample
        candidate = split_shot(self.project, sample.shot_id, sample.local)
        self._commit(candidate, sample.output)

    def open(self, path):
        candidate = load_project(path)
        self._commit(candidate, 0)
        self.dirty = False

    def save(self, path):
        save_project(path, self.project)
        self.dirty = False

    def export(self, path):
        export_reference(path, self.project, self.sample)
