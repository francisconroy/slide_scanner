"""Capture one loaded slide with ImageScanTool on Windows."""

import argparse
import os
from pathlib import Path
import sys
import time

from PIL import Image

DEFAULT_EXE = Path(
    r"C:\Program Files (x86)\35mm Film Scanner\ImageScanTool V2.0.1\ImageScanTool.exe"
)
MAIN_WINDOW = {"title": "Image Scan Tool", "class_name": "#32770", "visible_only": True}
IMAGE_SUFFIXES = {".bmp", ".jpeg", ".jpg", ".png", ".tif", ".tiff"}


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
        changed = [path for path, stamp in image_files(directory).items()
                   if stamp != before.get(path)]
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


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("batch_identifier", nargs="?", help="save in this subfolder of the CWD")
    parser.add_argument("--exe", type=Path, default=DEFAULT_EXE, help="ImageScanTool executable")
    parser.add_argument("--inspect", action="store_true", help="list controls without capturing")
    args = parser.parse_args()

    if sys.platform != "win32":
        parser.error("ImageScanTool automation requires Windows")
    batch = args.batch_identifier
    if batch is not None and (
        not batch or batch in {".", ".."} or Path(batch).name != batch
        or os.path.isreserved(batch)
    ):
        parser.error("batch_identifier must be a single valid Windows folder name")

    from pywinauto import Application, Desktop
    from pywinauto.application import AppStartError
    from pywinauto.findwindows import ElementAmbiguousError, ElementNotFoundError
    from pywinauto.timings import TimeoutError as AutomationTimeout

    output = Path.cwd() / batch if batch else Path.cwd()
    stage = "opening the ImageScanTool window"
    try:
        windows = Desktop(backend="win32").windows(**MAIN_WINDOW)
        app = Application(backend="win32")
        if len(windows) > 1:
            raise RuntimeError("Close the extra ImageScanTool windows, leaving only the one with Live View")
        if windows:
            handle = windows[0].handle
            app.connect(handle=handle)
            dlg = app.window(handle=handle)
        else:
            exe = args.exe.resolve(strict=True)
            app.start(f'"{exe}"', work_dir=str(exe.parent))
            dlg = app.window(**MAIN_WINDOW)
        dlg.wait("ready", timeout=30)
        if args.inspect:
            dlg.print_control_identifiers()
            return 0

        stage = "selecting Slide film type"
        slide = dlg.child_window(title="Slide", class_name="Button")
        slide.wait("ready", timeout=10).click()
        if not slide.is_checked():
            raise RuntimeError("Slide film type was not selected")

        stage = "setting the save location"
        output.mkdir(exist_ok=True)
        save_path = dlg.child_window(control_id=1005, class_name="Edit")
        save_path.wait("ready", timeout=10).set_edit_text(str(output))
        if save_path.window_text() != str(output):
            raise RuntimeError(f"ImageScanTool did not accept the save path {output}")

        stage = "taking a snapshot"
        snapshot = dlg.child_window(title="snapshot", class_name="Button")
        snapshot.wait("ready", timeout=10)
        print(f"Waiting 5 seconds before capturing the loaded slide into {output}", flush=True)
        time.sleep(5)
        snapshot.click()

        stage = "saving the snapshot"
        save = dlg.child_window(title="imagesave", class_name="Button")
        save.wait("ready", timeout=10)
        before = image_files(output)
        save.click()
        path, (width, height) = wait_for_image(output, before)
        print(f"Saved {path} ({width}x{height})")
    except (AppStartError, AutomationTimeout, ElementAmbiguousError, ElementNotFoundError,
            OSError, RuntimeError) as error:
        print(f"ImageScanTool test failed while {stage}: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())