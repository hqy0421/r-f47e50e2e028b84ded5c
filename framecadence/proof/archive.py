from dataclasses import dataclass
from hashlib import sha256
from io import BytesIO
import json
from zipfile import BadZipFile, ZIP_DEFLATED, ZipFile

from ..colour.look import Look
from ..colour.raster import apply_look
from ..exchange import _replace_bytes, json_bytes
from ..inspection.scopes import Limits, signals
from ..pixels import HEADER, ppm
from ..project import RASTER_HEIGHT, RASTER_WIDTH
from .ranges import MAX_PROOF_FRAMES, Span

ARCHIVE_SCHEMA = "framecadence.colour-proof/1"
PIXELS_BYTES = len(HEADER) + RASTER_WIDTH * RASTER_HEIGHT * 3
MAX_METADATA = 512 * 1024


def hash_bytes(data):
    return sha256(data).hexdigest()


def read_json_member(archive, name, maximum):
    item = archive.getinfo(name)
    if item.file_size < 1 or item.file_size > maximum:
        raise ValueError(f"{name} is outside the supported size.")
    data = json.loads(archive.read(item))
    if type(data) is not dict:
        raise ValueError(f"{name} needs a JSON record.")
    return data


def image_name(index, side):
    return f"frames/{index:06d}-{side}.ppm"


def read_ppm(archive, name, digest):
    item = archive.getinfo(name)
    if item.file_size != PIXELS_BYTES:
        raise ValueError(f"{name} has an invalid raster size.")
    image = archive.read(item)
    if not image.startswith(HEADER) or hash_bytes(image) != digest:
        raise ValueError(f"{name} failed the picture integrity check.")
    return image[len(HEADER):]


@dataclass(frozen=True)
class ProofFrame:
    number: int
    record: dict
    original: bytes
    proof: bytes
    before: dict
    after: dict


@dataclass(frozen=True)
class Proof:
    title: str
    project: str
    project_length: int
    look: Look
    limits: Limits
    span: Span
    frames: tuple[ProofFrame, ...]


def build_proof(inspector, span):
    frames = []
    for number in span.points(inspector.project.length, MAX_PROOF_FRAMES):
        view = inspector.inspect(number)
        frames.append(ProofFrame(
            number, view.reference, view.original, view.graded,
            view.first.summary(), view.second.summary(),
        ))
    return Proof(inspector.project.title, inspector.project_hash, inspector.project.length,
                 inspector.look, inspector.limits, span, tuple(frames))


def save_proof(path, proof):
    indices = tuple(proof.span.points(proof.project_length, MAX_PROOF_FRAMES))
    if indices != tuple(frame.number for frame in proof.frames):
        raise ValueError("The proof frames don't match the declared range.")
    meta = {
        "schema": ARCHIVE_SCHEMA, "programme": proof.title,
        "project_sha256": proof.project, "project_length": proof.project_length,
        "look": proof.look.encode(), "limits": proof.limits.encode(), "span": proof.span.encode(),
        "frames": [],
    }
    output = BytesIO()
    with ZipFile(output, "w", compression=ZIP_DEFLATED, compresslevel=4) as z:
        for frame in proof.frames:
            before = ppm(frame.original)
            after = ppm(frame.proof)
            z.writestr(image_name(frame.number, "before"), before)
            z.writestr(image_name(frame.number, "after"), after)
            meta["frames"].append({
                "number": frame.number, "reference": frame.record,
                "before_sha256": hash_bytes(before), "after_sha256": hash_bytes(after),
                "before": frame.before, "after": frame.after,
            })
        manifest = json_bytes(meta)
        if len(manifest) > MAX_METADATA:
            raise ValueError("The proof description is too large.")
        z.writestr("proof.json", manifest)
    _replace_bytes(path, output.getvalue())


def verify_frame(archive, raw, number, project, look, limits):
    record = raw.get("reference")
    if (type(record) is not dict or record.get("project_sha256") != project or
            record.get("program_frame") != number or type(record.get("shot")) is not str or
            type(record.get("source_frame")) is not int):
        raise ValueError("Invalid source reference in colour proof.")
    before = read_ppm(archive, image_name(number, "before"), raw.get("before_sha256"))
    after = read_ppm(archive, image_name(number, "after"), raw.get("after_sha256"))
    if record.get("image_sha256") != raw["before_sha256"]:
        raise ValueError("The original image and source reference do not agree.")
    if after != apply_look(before, look):
        raise ValueError(f"Frame {number} does not reproduce with the recorded look.")
    before_stats = signals(before, limits, detailed=False).summary()
    after_stats = signals(after, limits, detailed=False).summary()
    if raw.get("before") != before_stats or raw.get("after") != after_stats:
        raise ValueError(f"Frame {number} has inconsistent reported measurements.")
    return ProofFrame(number, record, before, after, before_stats, after_stats)


def read_proof(path):
    try:
        with ZipFile(path) as z:
            names = z.namelist()
            if len(names) != len(set(names)) or len(names) > 2 * MAX_PROOF_FRAMES + 1:
                raise ValueError("The proof contains unexpected or duplicate files.")
            data = read_json_member(z, "proof.json", MAX_METADATA)
            if data.get("schema") != ARCHIVE_SCHEMA:
                raise ValueError("The file is not a FrameCadence colour proof.")
            length = data.get("project_length")
            rows = data.get("frames")
            if type(length) is not int or length < 1 or not isinstance(rows, list):
                raise ValueError("Invalid programme identity or frame records.")
            title = data.get("programme")
            project = data.get("project_sha256")
            if not isinstance(title, str) or not isinstance(project, str) or len(project) != 64:
                raise ValueError("Missing programme name or source identity.")
            look = Look.decode(data.get("look"))
            limits = Limits.decode(data.get("limits"))
            span = Span.decode(data.get("span"))
            indices = tuple(span.points(length, MAX_PROOF_FRAMES))
            if (len(rows) != len(indices) or
                    any(type(row) is not dict or row.get("number") != number
                        for row, number in zip(rows, indices))):
                raise ValueError("Frame records do not match the declared range.")
            expected = {"proof.json", *(image_name(i, side) for i in indices for side in ("before", "after"))}
            if set(names) != expected:
                raise ValueError("The frame images do not match the declared range.")
            loaded = tuple(verify_frame(z, row, i, project, look, limits)
                           for row, i in zip(rows, indices))
            return Proof(title, project, length, look, limits, span, loaded)
    except (BadZipFile, KeyError, UnicodeError, RuntimeError, NotImplementedError) as error:
        raise ValueError("The selected proof archive cannot be read.") from error

