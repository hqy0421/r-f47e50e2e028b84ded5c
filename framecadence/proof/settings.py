from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path

from ..colour.look import LOOK_SCHEMA, Look
from ..exchange import _replace_bytes, json_bytes
from ..inspection.scopes import Limits

SETUP_SCHEMA = "framecadence.review-setup/1"
MAX_SETUP_BYTES = 32 * 1024


@dataclass(frozen=True)
class Setup:
    look: Look
    limits: Limits

    def payload(self):
        return {"look": self.look.encode(), "limits": self.limits.encode()}

    def identity(self):
        return sha256(json_bytes(self.payload())).hexdigest()

    def encode(self):
        return {"schema": SETUP_SCHEMA, **self.payload(), "identity": self.identity()}

    @classmethod
    def decode(cls, data, *, prior_limits=None):
        if not isinstance(data, dict):
            raise ValueError("Setup must be saved as a JSON record.")
        version = data.get("schema")
        if version == SETUP_SCHEMA:
            setup = cls(Look.decode(data.get("look")), Limits.decode(data.get("limits")))
            if setup.identity() != data.get("identity"):
                raise ValueError("Setup parameters do not match the recorded identity.")
            return setup
        if version == LOOK_SCHEMA:
            return cls(Look.decode(data), prior_limits or Limits())
        raise ValueError("The file is neither a proof setup nor a standalone look.")

    def description(self):
        return (
            f"{self.look.label} · luma {self.limits.low}–{self.limits.high} · "
            f"spread ≤ {self.limits.spread}"
        )

    def matches(self, inspector):
        return self.look == inspector.look and self.limits == inspector.limits


def load_setup(path, prior_limits=None):
    with Path(path).open("rb") as stream:
        encoded = stream.read(MAX_SETUP_BYTES + 1)
    if len(encoded) > MAX_SETUP_BYTES:
        raise ValueError("Setup file is too large.")
    try:
        return Setup.decode(json.loads(encoded), prior_limits=prior_limits)
    except UnicodeDecodeError as error:
        raise ValueError("Setup is not valid JSON text.") from error


def save_setup(path, setup):
    _replace_bytes(path, json_bytes(setup.encode()))

