"""Analyze captured slides for blank end markers."""

from pathlib import Path

from PIL import Image, ImageChops


def near_white_fraction(path: Path, brightness: int) -> float:
    """Measure the fraction of central pixels with all three channels near white."""
    with Image.open(path) as image:
        # Ignore the outer 10% on each side so the slide mount does not dominate.
        x, y = image.width // 10, image.height // 10
        rgb = image.crop((x, y, image.width - x, image.height - y)).convert("RGB")
        red, green, blue = rgb.split()
        darkest = ImageChops.darker(ImageChops.darker(red, green), blue)
        return sum(darkest.histogram()[brightness:]) / (rgb.width * rgb.height)
