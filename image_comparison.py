"""Compare captured slide images for near duplicates."""

from io import BytesIO

from PIL import Image, ImageChops, ImageStat


def comparison_thumbnail(png: bytes) -> Image.Image:
    with Image.open(BytesIO(png), formats=["PNG"]) as image:
        return image.convert("RGB").resize((128, 128), Image.Resampling.LANCZOS)


def frame_difference(previous: Image.Image, current: Image.Image) -> float:
    return sum(ImageStat.Stat(ImageChops.difference(previous, current)).mean) / 3
