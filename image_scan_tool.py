"""Operate a single, automation-owned ImageScanTool session on Windows."""

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
import subprocess
import sys
from typing import TYPE_CHECKING

from util import image_files, wait_for_image, windows_process_running

if TYPE_CHECKING:
    from pywinauto.application import WindowSpecification

DEFAULT_EXE = Path(
    r"C:\Program Files (x86)\35mm Film Scanner\ImageScanTool V2.0.1\ImageScanTool.exe"
)
MAIN_WINDOW = {"title": "Image Scan Tool", "class_name": "#32770", "visible_only": True}


class ImageScanTool:
    def __init__(self, dialog: "WindowSpecification") -> None:
        self._dialog = dialog
        self._output: Path | None = None

    def print_controls(self) -> None:
        self._dialog.print_control_identifiers()

    def configure(self, output: Path) -> None:
        """Select Slide film type and direct subsequent captures to output."""
        self._output = None
        slide = self._dialog.child_window(title="Slide", class_name="Button")
        slide.wait("ready", timeout=10).click()
        if not slide.is_checked():
            raise RuntimeError("Slide film type was not selected")

        output = output.absolute()
        output.mkdir(exist_ok=True)
        save_path = self._dialog.child_window(control_id=1005, class_name="Edit")
        save_path.wait("ready", timeout=10).set_edit_text(str(output))
        if save_path.window_text() != str(output):
            raise RuntimeError(f"ImageScanTool did not accept the save path {output}")

        self._dialog.child_window(title="snapshot", class_name="Button").wait("ready", timeout=10)
        self._output = output

    def capture(self) -> tuple[Path, tuple[int, int]]:
        """Take one snapshot, save it, and return its path and dimensions."""
        if self._output is None:
            raise RuntimeError("Configure ImageScanTool before capturing")
        snapshot = self._dialog.child_window(title="snapshot", class_name="Button")
        snapshot.wait("ready", timeout=10).click()

        save = self._dialog.child_window(title="imagesave", class_name="Button")
        save.wait("ready", timeout=10)
        before = image_files(self._output)
        save.click()
        return wait_for_image(self._output, before)


@contextmanager
def open_image_scan_tool(executable: Path = DEFAULT_EXE) -> Iterator[ImageScanTool]:
    """Start a fresh instance, and close only that instance on exit."""
    if sys.platform != "win32":
        raise RuntimeError("ImageScanTool automation requires Windows")

    import win32api
    import win32con
    import win32event
    from pywinauto import Application
    from pywinauto.application import AppStartError
    from pywinauto.findwindows import ElementAmbiguousError, ElementNotFoundError
    from pywinauto.timings import TimeoutError as AutomationTimeout
    from winerror import ERROR_ALREADY_EXISTS

    mutex = None
    app = None
    window = None
    try:
        try:
            mutex = win32event.CreateMutex(None, False, r"Local\slide_scanner.ImageScanTool")
            if win32api.GetLastError() == ERROR_ALREADY_EXISTS:
                raise RuntimeError("Another scanner automation run is already active")
            if windows_process_running(DEFAULT_EXE.name, executable.name):
                raise RuntimeError("ImageScanTool is already running; close it before starting")
            exe = executable.resolve(strict=True)
            app = Application(backend="win32")
            app.start(f'"{exe}"', work_dir=str(exe.parent))
            dialog = app.window(**MAIN_WINDOW)
            window = dialog.wait("ready", timeout=30).wrapper_object()
        except (AppStartError, AutomationTimeout, ElementAmbiguousError, ElementNotFoundError,
                OSError, RuntimeError, subprocess.SubprocessError, win32api.error) as error:
            raise RuntimeError(f"Could not open ImageScanTool: {error}") from error

        try:
            yield ImageScanTool(dialog)
        except (AutomationTimeout, ElementAmbiguousError, ElementNotFoundError, win32api.error) as error:
            raise RuntimeError(f"ImageScanTool control failed: {error}") from error
    finally:
        pending_error = sys.exception()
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
            message = f"Could not close the ImageScanTool instance started by this run: {error}"
            if pending_error is None:
                raise RuntimeError(message) from error
            pending_error.add_note(message)
        finally:
            if mutex is not None:
                mutex.Close()
