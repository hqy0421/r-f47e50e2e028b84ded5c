"""Project persistence and portable frame-reference evidence."""

from dataclasses import asdict
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
from zipfile import BadZipFile, ZIP_DEFLATED, ZipFile

from .pixels import HEADER, ppm, render
from ..conform.project import Project, Reel, Shot, RASTER_HEIGHT, RASTER_WIDTH, rational, validate

PROJECT_SCHEMA = "framecadence.project/1"
REFERENCE_SCHEMA = "framecadence.reference/1"


def json_bytes(data):
    return (json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def encode_project(project):
    return json_bytes({
        "schema": PROJECT_SCHEMA,
        "title": project.title,
        "fps": str(project.fps),
        "reels": [dict(asdict(reel), fps=str(reel.fps)) for reel in project.reels],
        "shots": [dict(asdict(shot), start=str(shot.start), speed=str(shot.speed))
                  for shot in project.shots],
    })


def decode_project(data):
    try:
        row = json.loads(data)
        if row["schema"] != PROJECT_SCHEMA:
            raise ValueError("Unrecognized project schema.")
        reels = tuple(Reel(**dict(item, fps=rational(item["fps"]),
                                  cadence=tuple(item.get("cadence", ()))))
                      for item in row["reels"])
        shots = tuple(Shot(**dict(item, start=rational(item["start"]),
                                  speed=rational(item["speed"]))) for item in row["shots"])
        project = Project(row["title"], rational(row["fps"]), reels, shots)
    except (KeyError, TypeError, UnicodeError) as error:
        raise ValueError("Incomplete or malformed FrameCadence project.") from error
    return validate(project)


def _replace_bytes(path, data):
    path = Path(path)
    temp_path = None
    try:
        with NamedTemporaryFile(dir=path.parent, prefix=".framecadence-", delete=False) as temp:
            temp_path = Path(temp.name)
            temp.write(data)
        os.replace(temp_path, path)
    finally:
        if temp_path is not None:
            temp_path.unlink(missing_ok=True)


def load_project(path):
    return decode_project(Path(path).read_bytes())


def save_project(path, project):
    _replace_bytes(path, encode_project(validate(project)))


def make_reference(project, sample):
    image = ppm(render(project, sample))
    record = {
        "schema": REFERENCE_SCHEMA,
        "project": project.title,
        "project_sha256": sha256(encode_project(project)).hexdigest(),
        "program_fps": str(project.fps),
        "program_frame": sample.output,
        "program_seconds": str(sample.seconds),
        "shot": sample.shot_id,
        "shot_frame": sample.local,
        "reel": sample.reel_id,
        "source_cursor": str(sample.cursor),
        "source_frame": sample.frame,
        "fields": [asdict(field) for field in sample.fields],
        "image_sha256": sha256(image).hexdigest(),
    }
    return record, image


def export_reference(path, project, sample):
    record, image = make_reference(project, sample)
    buffer = BytesIO()
    with ZipFile(buffer, "w", compression=ZIP_DEFLATED) as archive:
        archive.writestr("reference.ppm", image)
        archive.writestr("reference.json", json_bytes(record))
    _replace_bytes(path, buffer.getvalue())


def read_reference(path):
    try:
        with ZipFile(path) as archive:
            if sorted(archive.namelist()) != ["reference.json", "reference.ppm"]:
                raise ValueError("Expected a single image and frame record.")
            max_image = len(HEADER) + RASTER_WIDTH * RASTER_HEIGHT * 3
            if (archive.getinfo("reference.ppm").file_size != max_image or
                    archive.getinfo("reference.json").file_size > 65536):
                raise ValueError("Unexpected reference image or record size.")
            image = archive.read("reference.ppm")
            record = json.loads(archive.read("reference.json"))
        if (not isinstance(record, dict) or record.get("schema") != REFERENCE_SCHEMA or
                not image.startswith(HEADER) or record.get("image_sha256") != sha256(image).hexdigest()):
            raise ValueError("Reference image, record or digest is invalid.")
        if (type(record.get("program_frame")) is not int or type(record.get("source_frame")) is not int or
                not isinstance(record.get("reel"), str) or not isinstance(record.get("shot"), str)):
            raise ValueError("Reference record is missing its frame identity.")
        return record, image
    except (BadZipFile, RuntimeError, NotImplementedError, UnicodeError) as error:
        raise ValueError("Unreadable FrameCadence reference.") from error
