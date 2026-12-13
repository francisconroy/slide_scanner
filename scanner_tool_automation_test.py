"""Capture one loaded slide with ImageScanTool on Windows."""

import argparse
import csv
import os
from pathlib import Path
import subprocess
import sys
import time

from PIL import Image

from advance import DEFAULT_ADVANCE_URL, advance_slide

DEFAULT_EXE = Path(
    r"C:\Program Files (x86)\35mm Film Scanner\ImageScanTool V2.0.1\ImageScanTool.exe"
)
MAIN_WINDOW = {"title": "Image Scan Tool", "class_name": "#32770", "visible_only": True}
IMAGE_SUFFIXES = {".bmp", ".jpeg", ".jpg", ".png", ".tif", ".tiff"}


def ensure_scanner_closed(exe: Path) -> None:
    result = subprocess.run(
        ["tasklist.exe", "/FO", "CSV", "/NH"],
        capture_output=True, text=True, errors="replace", check=True, timeout=10,
    )
    names = {DEFAULT_EXE.name.casefold(), exe.name.casefold()}
    if any(row and row[0].casefold() in names for row in csv.reader(result.stdout.splitlines())):
        raise RuntimeError("ImageScanTool is already running; close it before starting the test")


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
    parser.add_argument("--advance-first", action="store_true", help="advance once before capturing")
    parser.add_argument("--advance-url", default=DEFAULT_ADVANCE_URL)
    args = parser.parse_args()

    if args.inspect and args.advance_first:
        parser.error("--inspect cannot be combined with --advance-first")
    if sys.platform != "win32":
        parser.error("ImageScanTool automation requires Windows")
    batch = args.batch_identifier
    if batch is not None and (
        not batch or batch in {".", ".."} or Path(batch).name != batch
        or os.path.isreserved(batch)
    ):
        parser.error("batch_identifier must be a single valid Windows folder name")

    import win32api
    import win32con
    import win32event
    from pywinauto import Application
    from pywinauto.application import AppStartError
    from pywinauto.findwindows import ElementAmbiguousError, ElementNotFoundError
    from pywinauto.timings import TimeoutError as AutomationTimeout
    from winerror import ERROR_ALREADY_EXISTS

    output = Path.cwd() / batch if batch else Path.cwd()
    stage = "opening the ImageScanTool window"
    mutex = None
    app = None
    window = None
    result = 0
    try:
        mutex = win32event.CreateMutex(None, False, r"Local\slide_scanner.ImageScanTool")
        if win32api.GetLastError() == ERROR_ALREADY_EXISTS:
            raise RuntimeError("Another scanner automation run is already active")
        ensure_scanner_closed(args.exe)
        exe = args.exe.resolve(strict=True)
        app = Application(backend="win32")
        app.start(f'"{exe}"', work_dir=str(exe.parent))
        dlg = app.window(**MAIN_WINDOW)
        window = dlg.wait("ready", timeout=30).wrapper_object()
        if args.inspect:
            dlg.print_control_identifiers()
        else:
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

            stage = "waiting for the capture controls"
            snapshot = dlg.child_window(title="snapshot", class_name="Button")
            save = dlg.child_window(title="imagesave", class_name="Button")
            snapshot.wait("ready", timeout=10)

            if args.advance_first:
                stage = "advancing to the first slide"
                advance_slide(args.advance_url)

            stage = "taking a snapshot"
            print(f"Waiting 5 seconds before capturing the loaded slide into {output}", flush=True)
            time.sleep(5)
            snapshot.click()

            stage = "saving the snapshot"
            save.wait("ready", timeout=10)
            before = image_files(output)
            save.click()
            path, (width, height) = wait_for_image(output, before)
            print(f"Saved {path} ({width}x{height})")
    except (AppStartError, AutomationTimeout, ElementAmbiguousError, ElementNotFoundError,
            OSError, RuntimeError, subprocess.SubprocessError, win32api.error) as error:
        print(f"ImageScanTool test failed while {stage}: {error}", file=sys.stderr)
        result = 1
    finally:
        try:
            if app is not None and app.process is not None and app.is_process_running():
                if window is not None:
                    try:
                        window.post_message(win32con.WM_CLOSE)
                        app.wait_for_process_exit(timeout=5)
                    except (AutomationTimeout, win32api.error):
                        app.kill()
                else:
                    app.kill()
                app.wait_for_process_exit(timeout=5)
        except (AutomationTimeout, OSError, win32api.error) as error:
            print(f"Could not close the ImageScanTool instance started by this test: {error}",
                  file=sys.stderr)
            result = 1
        finally:
            if mutex is not None:
                mutex.Close()
    return result


if __name__ == "__main__":
    raise SystemExit(main())