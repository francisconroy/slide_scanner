import csv
import os
from pathlib import Path
import subprocess
import time

from PIL import Image

IMAGE_SUFFIXES = {".bmp", ".jpeg", ".jpg", ".png", ".tif", ".tiff"}


def batch_directory(batch_identifier: str | None, *, parent: Path = Path(".")) -> Path:
    directory = Path.cwd() / parent
    if batch_identifier is None:
        return directory
    if (
        not batch_identifier or batch_identifier in {".", ".."}
        or Path(batch_identifier).name != batch_identifier
        or os.path.isreserved(batch_identifier)
    ):
        raise ValueError("batch_identifier must be a single valid Windows folder name")
    return directory / batch_identifier


def windows_process_running(*executable_names: str) -> bool:
    result = subprocess.run(
        ["tasklist.exe", "/FO", "CSV", "/NH"],
        capture_output=True, text=True, errors="replace", check=True, timeout=10,
    )
    names = {name.casefold() for name in executable_names}
    return any(row and row[0].casefold() in names for row in csv.reader(result.stdout.splitlines()))


def image_files(directory: Path) -> dict[Path, tuple[int, int]]:
    images = {}
    for path in directory.iterdir():
        if path.suffix.lower() in IMAGE_SUFFIXES and path.is_file():
            stat = path.stat()
            images[path] = (stat.st_mtime_ns, stat.st_size)
    return images


def wait_for_image(
    directory: Path, before: dict[Path, tuple[int, int]], timeout: float = 20
) -> tuple[Path, tuple[int, int]]:
    deadline = time.monotonic() + timeout
    last_error = None
    while time.monotonic() < deadline:
        changed = [
            path for path, stamp in image_files(directory).items()
            if stamp != before.get(path)
        ]
        if len(changed) > 1:
            raise RuntimeError(f"Expected one saved image, found {len(changed)} in {directory}")
        if changed:
            path = changed[0]
            try:
                with Image.open(path) as image:
                    image.load()
                    return path, image.size
            except OSError as error:
                last_error = error
        time.sleep(0.25)
    detail = f": {last_error}" if last_error else ""
    raise RuntimeError(f"No new or updated readable image saved in {directory}{detail}")
