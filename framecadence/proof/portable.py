from base64 import b64encode
from collections import Counter
from html import escape
from struct import pack
from zlib import compress, crc32

from ..colour.raster import mask_excursions, validate_raster
from ..exchange import _replace_bytes
from ..project import RASTER_HEIGHT, RASTER_WIDTH
from .ranges import frame_state

PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


def png_chunk(kind, bytes_):
    payload = kind + bytes_
    return pack(">I", len(bytes_)) + payload + pack(">I", crc32(payload) & 0xffffffff)


def rgb_png(picture):
    validate_raster(picture)
    stride = RASTER_WIDTH * 3
    samples = b"".join(b"\0" + picture[i:i+stride] for i in range(0, len(picture), stride))
    header = pack(">IIBBBBB", RASTER_WIDTH, RASTER_HEIGHT, 8, 2, 0, 0, 0)
    return (PNG_MAGIC + png_chunk(b"IHDR", header) + png_chunk(b"sRGB", b"\x00") +
            png_chunk(b"IDAT", compress(samples, 5)) + png_chunk(b"IEND", b""))


def image_data(picture):
    return "data:image/png;base64," + b64encode(rgb_png(picture)).decode("ascii")


def legible(value):
    return escape(str(value), quote=True)


def img(picture, label):
    return (
        "<figure>"
        f"<img src='{image_data(picture)}' width='{RASTER_WIDTH}' height='{RASTER_HEIGHT}' alt='{legible(label)}'>"
        f"<figcaption>{legible(label)}</figcaption>"
        "</figure>"
    )


def count_rows(frame):
    for key, label in (
        ("luma_min", "Minimum luma"), ("luma_max", "Maximum luma"),
        ("luma_mean", "Mean luma"), ("under", "Below floor"),
        ("over", "Above ceiling"), ("spread", "Beyond colour spread"), ("clipped", "Channel endpoints"),
    ):
        yield label, frame.before[key], frame.after[key]


def measurements_table(frame):
    text = [
        "<table><thead><tr><th scope='col'>Measurement</th><th scope='col'>Assembled</th>"
        "<th scope='col'>Proof</th></tr></thead><tbody>"
    ]
    for label, before, after in count_rows(frame):
        text.append(f"<tr><th scope='row'>{label}</th><td>{before}</td><td>{after}</td></tr>")
    text.append("</tbody></table>")
    return "".join(text)


def native_source(record):
    fields = record.get("fields")
    if not isinstance(fields, list) or not fields:
        return f"Progressive film frame {record['source_frame']}"
    descriptions = []
    for item in fields:
        if type(item) is not dict:
            raise ValueError("Recorded source field is invalid.")
        parity, frame, unit = item.get("parity"), item.get("frame"), item.get("unit")
        marker = " · tail fill" if item.get("synthetic") else ""
        descriptions.append(f"{parity} rows from film {frame}, native field {unit}{marker}")
    return " / ".join(descriptions)


def frame_block(frame, limits, show_mask):
    ref = frame.record
    pictures = img(frame.original, "Assembled programme") + img(frame.proof, "Recorded proof look")
    if show_mask:
        pictures += img(mask_excursions(frame.proof, limits), "Inspection limit mask")
    return (
        f"<section id='frame-{frame.number}'>"
        f"<h2>Programme frame {frame.number}</h2>"
        f"<p>{legible(ref['shot'])} · reel {legible(ref['reel'])} · {legible(ref.get('program_seconds', ''))} s</p>"
        f"<p>{legible(native_source(ref))}</p>"
        f"<div class='pictures'>{pictures}</div>"
        f"{measurements_table(frame)}"
        "</section>"
    )


def nav_by_shot(frames):
    counts = Counter(frame.record["shot"] for frame in frames)
    first = {}
    for item in frames:
        first.setdefault(item.record["shot"], item.number)
    items = []
    for shot, number in first.items():
        items.append(f"<li><a href='#frame-{number}'>{legible(shot)}</a> · {counts[shot]} recorded</li>")
    return "<ul>" + "".join(items) + "</ul>"


STYLE = """
:root { font: 16px/1.5 system-ui, sans-serif; color: #20272d; background: #edf0ef; }
body { margin: auto; max-width: 67rem; padding: 1.4rem; }
header, section { padding: 1.2rem; background: white; border: 1px solid #cdd6d6; border-radius: .45rem; }
section { margin-block: .85rem; }
h1, h2 { margin: 0 0 .4rem; }
p { margin-block: .35rem; }
.pictures { display: flex; flex-wrap: wrap; gap: .75rem; background: #f3f6f5; padding: .8rem; }
figure { margin: 0; }
img { display: block; border: 1px solid #334855; }
table { border-collapse: collapse; text-align: left; font-variant-numeric: tabular-nums; }
td, th { border-bottom: 1px solid #d7e1e0; padding: .22rem .7rem; }
caption { text-align: left; }
@media print {
  :root { color: black; background: white; }
  body { max-width: none; padding: 0; }
  nav { display: none; }
  header, section { break-inside: avoid; border-color: #999; }
}
"""


def state_overview(frames):
    counts = Counter(frame_state({"after": frame.after}) for frame in frames)
    states = (
        "range excursion",
        "colour excursion",
        "clipped channel",
        "within review limits",
    )
    summary = ["<h2>Sampled picture status</h2><dl>"]
    for status in states:
        if counts[status]:
            summary.append(f"<dt>{status.capitalize()}</dt><dd>{counts[status]} frames</dd>")
    summary.append("</dl>")
    return "".join(summary)


def render_handoff(proof, show_mask):
    top = [
        "<!doctype html><html lang='en'><meta charset='utf-8'>",
        "<meta name='viewport' content='width=device-width,initial-scale=1'>",
        f"<title>{legible(proof.title)} colour proof</title><style>{STYLE}</style><body>",
        f"<header><h1>{legible(proof.title)}</h1><p>Recorded look: {legible(proof.look.label)}</p>",
        f"<p>Programme {legible(proof.project)}.</p>",
        f"<p>Frames {proof.span.first} to {proof.span.last} sampled every {proof.span.stride}. "
        f"Luma {proof.limits.low}–{proof.limits.high} · colour spread {proof.limits.spread}.</p>",
    ]
    if show_mask:
        top.append("<p>Mask: blue below the luma floor, orange above the ceiling, yellow for colour spread.</p>")
    top.append(state_overview(proof.frames))
    top.append("<nav aria-label='Recorded shots'>" + nav_by_shot(proof.frames) + "</nav></header><main>")
    body = [frame_block(frame, proof.limits, show_mask) for frame in proof.frames]
    return "\n".join([*top, *body, "</main></body></html>"]).encode("utf-8")


def save_handoff(path, proof, show_mask=True):
    _replace_bytes(path, render_handoff(proof, show_mask))

