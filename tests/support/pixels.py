"""Pixel probes for the rendered pages in e2e tests."""

from __future__ import annotations

import struct

from PIL import Image

Color = tuple[int, int, int]


def bbox_of(image: Image.Image, color: Color, tolerance: int = 0) -> tuple[int, int, int, int] | None:
    """Bounding box (left, top, right, bottom inclusive) of pixels near ``color``."""
    red, green, blue = color
    pixels = image.load()
    xs: list[int] = []
    ys: list[int] = []
    for y in range(image.height):
        for x in range(image.width):
            r, g, b = pixels[x, y]
            if abs(r - red) <= tolerance and abs(g - green) <= tolerance and abs(b - blue) <= tolerance:
                xs.append(x)
                ys.append(y)
    if not xs:
        return None
    return min(xs), min(ys), max(xs), max(ys)


def ink_bbox(image: Image.Image, background: Color = (255, 255, 255), tolerance: int = 12) -> tuple[int, int, int, int] | None:
    """Bounding box of pixels that differ from ``background``."""
    pixels = image.load()
    xs: list[int] = []
    ys: list[int] = []
    for y in range(image.height):
        for x in range(image.width):
            r, g, b = pixels[x, y]
            if abs(r - background[0]) > tolerance or abs(g - background[1]) > tolerance or abs(b - background[2]) > tolerance:
                xs.append(x)
                ys.append(y)
    if not xs:
        return None
    return min(xs), min(ys), max(xs), max(ys)


def region_is_color(image: Image.Image, box: tuple[int, int, int, int], color: Color, tolerance: int = 0) -> bool:
    """Whether every pixel in ``box`` (left, top, right, bottom exclusive) is ``color``."""
    left, top, right, bottom = box
    pixels = image.load()
    for y in range(top, bottom):
        for x in range(left, right):
            if _distance(pixels[x, y], color) > tolerance:
                return False
    return True


def pixels(image: Image.Image) -> list[tuple[int, ...]]:
    """Flat list of pixel tuples for L/RGB/RGBA images (one value per channel)."""
    data = image.tobytes()
    if image.mode == "L":
        return [(value,) for value in data]
    return list(struct.iter_unpack({"RGB": "BBB", "RGBA": "BBBB"}[image.mode], data))


def count_pixels(image: Image.Image, color: Color, tolerance: int = 0) -> int:
    return sum(1 for pixel in pixels(image) if _distance(pixel, color) <= tolerance)


def _distance(pixel, color: Color) -> int:
    if len(pixel) == 1:  # L-mode images yield a single grey value per pixel
        pixel = pixel * 3
    return max(abs(pixel[0] - color[0]), abs(pixel[1] - color[1]), abs(pixel[2] - color[2]))


def pixel_difference(first: Image.Image, second: Image.Image) -> int:
    """Number of pixels whose colour differs between two equally sized images."""
    assert first.size == second.size
    return sum(1 for a, b in zip(pixels(first), pixels(second), strict=True) if a[:3] != b[:3])


def composite_over_white(image: Image.Image) -> Image.Image:
    background = Image.new("RGB", image.size, (255, 255, 255))
    background.paste(image, (0, 0), image)
    return background
