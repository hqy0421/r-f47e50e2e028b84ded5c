from functools import lru_cache

from ..project import RASTER_HEIGHT, RASTER_WIDTH
from .look import RGB

PIXELS = RASTER_WIDTH * RASTER_HEIGHT
PIXEL_BYTES = PIXELS * 3


def validate_raster(rgb):
    if not isinstance(rgb, bytes) or len(rgb) != PIXEL_BYTES:
        raise ValueError("A full 192 by 108 RGB raster is required.")
    return rgb


def luma(r, g, b):
    return (54 * r + 183 * g + 19 * b + 128) >> 8


def clamp(value):
    return max(0, min(255, value))


@lru_cache(maxsize=48)
def ramps(level):
    if level.floor == 0 and level.ceiling == 255 and level.gamma == 100 and level.trim == 0:
        return bytes(range(256))
    table = bytearray()
    span = level.ceiling - level.floor
    exponent = level.gamma / 100
    for value in range(256):
        levelled = clamp(round((value - level.floor) * 255 / span)) / 255
        table.append(clamp(round(levelled ** exponent * 255) + level.trim))
    return bytes(table)


def apply_look(original, look):
    validate_raster(original)
    look.checked()
    tables = [ramps(getattr(look, name)) for name in RGB]
    changed = [original[i::3].translate(tables[i]) for i in range(3)]
    result = bytearray(len(original))
    if look.saturation == 100:
        for i, channel in enumerate(changed):
            result[i::3] = channel
        return bytes(result)
    for i, (r, g, b) in enumerate(zip(*changed)):
        grey = luma(r, g, b)
        for channel, value in enumerate((r, g, b)):
            result[i * 3 + channel] = clamp(grey + round((value - grey) * look.saturation / 100))
    return bytes(result)


def mask_excursions(rgb, limits):
    validate_raster(rgb)
    limits.checked()
    result = bytearray(PIXEL_BYTES)
    for pos in range(0, PIXEL_BYTES, 3):
        r, g, b = rgb[pos:pos+3]
        Y = luma(r, g, b)
        if Y < limits.low:
            color = (30, 114, 242)
        elif Y > limits.high:
            color = (250, 105, 53)
        elif max(r, g, b) - min(r, g, b) > limits.spread:
            color = (237, 213, 76)
        else:
            color = (Y, Y, Y)
        result[pos:pos+3] = bytes(color)
    return bytes(result)


def patch_at(rgb, x, y, radius):
    validate_raster(rgb)
    if type(x) is not int or not 0 <= x < RASTER_WIDTH or type(y) is not int or not 0 <= y < RASTER_HEIGHT:
        raise ValueError("Sample point is outside the picture.")
    if type(radius) is not int or not 0 <= radius <= 10:
        raise ValueError("Patch radius must be between 0 and 10 pixels.")
    pixels = []
    bounds = (
        max(0, x - radius), max(0, y - radius),
        min(RASTER_WIDTH, x + radius + 1), min(RASTER_HEIGHT, y + radius + 1),
    )
    for yy in range(bounds[1], bounds[3]):
        for xx in range(bounds[0], bounds[2]):
            index = (yy * RASTER_WIDTH + xx) * 3
            pixels.append(rgb[index:index+3])
    values = list(zip(*pixels))
    return {
        "rect": bounds, "size": len(pixels),
        "mean": tuple(round(sum(channel) / len(channel), 2) for channel in values),
        "min": tuple(min(channel) for channel in values),
        "max": tuple(max(channel) for channel in values),
        "luma_mean": round(sum(luma(*pixel) for pixel in pixels) / len(pixels), 2),
    }

