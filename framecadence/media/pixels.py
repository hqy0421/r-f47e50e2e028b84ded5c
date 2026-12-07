"""Original moving geometric footage and scan-line assembly."""

from functools import lru_cache

from ..conform.project import RASTER_HEIGHT as HEIGHT, RASTER_WIDTH as WIDTH

_PALETTES = {
    "amber": ((33, 29, 43), (229, 160, 68), (94, 175, 173)),
    "lagoon": ((19, 38, 51), (69, 190, 168), (240, 185, 103)),
    "plum": ((43, 33, 57), (208, 127, 174), (137, 186, 231)),
}
HEADER = f"P6\n{WIDTH} {HEIGHT}\n255\n".encode("ascii")


@lru_cache(maxsize=128)
def raster(reel, frame):
    if not 0 <= frame < reel.frames:
        raise ValueError("Image frame outside the source reel.")
    paper, ink, accent = _PALETTES[reel.palette]
    origin_x = 19 + ((frame * 5 + reel.seed * 9) % 148)
    origin_y = 20 + ((frame * 3 + reel.seed) % 59)
    rgb = bytearray()
    for y in range(HEIGHT):
        for x in range(WIDTH):
            dx, dy = x - origin_x, y - origin_y
            if abs(dx) + abs(dy) <= 17:
                color = ink if abs(dx) + abs(dy) > 10 else accent
            elif abs(y - (30 + (x + frame * 6) % 57)) <= 2:
                color = accent
            elif x % 24 == 0 or y % 18 == 0:
                color = tuple(value + 20 for value in paper)
            else:
                color = tuple(value + (x + 2 * y + frame) % 15 for value in paper)
            # Gray-code ticket along the lower edge distinguishes adjacent film frames.
            if 96 <= y < 102 and 12 <= x < 156:
                bit = (x - 12) // 9
                if (x - 12) % 9 < 7:
                    code = frame ^ (frame >> 1)
                    color = ink if code & (1 << bit) else paper
            rgb.extend(color)
    return bytes(rgb)


def render(project, sample):
    reel = project.reel(sample.reel_id)
    if not sample.fields:
        return raster(reel, sample.frame)
    by_parity = {field.parity: raster(reel, field.frame) for field in sample.fields}
    stride = WIDTH * 3
    return b"".join(by_parity["top" if row % 2 == 0 else "bottom"][row*stride:(row+1)*stride]
                    for row in range(HEIGHT))


def ppm(rgb):
    if len(rgb) != WIDTH * HEIGHT * 3:
        raise ValueError("Unexpected raster size.")
    return HEADER + rgb
