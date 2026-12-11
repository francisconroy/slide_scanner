import tempfile
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from io import BytesIO
from pathlib import Path
from subprocess import CompletedProcess, run as run_subprocess
from threading import Thread
from unittest.mock import patch

from PIL import Image

from main import advance_slide, capture_image, scan_slides


def frame(left: int, right: int) -> bytes:
    image = Image.new("L", (2, 1))
    image.putdata([left, right])
    data = BytesIO()
    image.save(data, format="PNG")
    return data.getvalue()


class AdvanceSlideTests(unittest.TestCase):
    def test_sends_one_get_and_does_not_follow_redirects_or_retry(self):
        requests = []

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                requests.append(self.path)
                status = {"/advance?tray=1": 200, "/redirect": 302}.get(self.path, 500)
                self.send_response(status)
                if status == 302:
                    self.send_header("Location", "/advance?tray=1")
                self.end_headers()

            def log_message(self, *_args):
                pass

        with HTTPServer(("127.0.0.1", 0), Handler) as server:
            worker = Thread(target=server.serve_forever)
            worker.start()
            try:
                url = f"http://127.0.0.1:{server.server_port}"
                advance_slide(f"{url}/advance?tray=1")
                with self.assertRaisesRegex(RuntimeError, "HTTP 302"):
                    advance_slide(f"{url}/redirect")
                with self.assertRaisesRegex(RuntimeError, "HTTP 500"):
                    advance_slide(f"{url}/failure")
            finally:
                server.shutdown()
                worker.join()

        self.assertEqual(requests, ["/advance?tray=1", "/redirect", "/failure"])


class CaptureImageTests(unittest.TestCase):
    def test_fs500_decodes_bggr_at_native_width(self):
        raw = (bytes([220, 128] * 4) + bytes([128, 32] * 4)) * 4

        def run(command, **kwargs):
            if "v4l2" in command:
                self.assertIn("copy", command)
                return CompletedProcess(command, 0, stdout=raw)
            return run_subprocess(command, **kwargs)

        with (
            patch("main.DEFAULT_RESOLUTION", (4, 8)),
            patch("main.is_fs500", return_value=True),
            patch("main.subprocess.run", side_effect=run),
        ):
            png = capture_image(Path("/dev/video2"), (4, 8))

        with Image.open(BytesIO(png)) as image:
            self.assertEqual(image.size, (8, 8))
            self.assertEqual(image.getpixel((4, 4)), (32, 128, 220))

    def test_rejects_size_fallback(self):
        with (
            patch("main.get_ffmpeg_exe", return_value="ffmpeg"),
            patch("main.is_fs500", return_value=False),
            patch("main.subprocess.run", return_value=CompletedProcess([], 0, stdout=frame(0, 0))) as run,
        ):
            with self.assertRaisesRegex(RuntimeError, "Camera returned 2x1 instead of 1184x1600"):
                capture_image(Path("/dev/video2"), (1184, 1600))
        command = run.call_args.args[0]
        self.assertEqual(command[command.index("-video_size") + 1], "1184x1600")


class ScanSlidesTests(unittest.TestCase):
    def test_compares_only_against_previous_slide_and_stops_on_near_repeat(self):
        first, second = frame(20, 20), frame(255, 255)
        slides = [first, second, first]
        url = "http://example.test/advance"
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory)
            saved_at_advance = []

            def check_saved(advance_url):
                self.assertEqual(advance_url, url)
                saved_at_advance.append(len(list(output.glob("run-*/slide-*.png"))))

            with (
                patch("main.capture_image", side_effect=[*slides, frame(21, 21)]) as capture,
                patch("main.advance_slide", side_effect=check_saved),
            ):
                scan_slides(output, url, output, (2, 1), 4, 0)

            self.assertEqual(capture.call_count, 4)
            self.assertEqual(saved_at_advance, [1, 2, 3])
            paths = sorted(output.glob("run-*/slide-*.png"))
            self.assertEqual([path.name for path in paths], ["slide-0001.png", "slide-0002.png", "slide-0003.png"])
            self.assertEqual([path.read_bytes() for path in paths], slides)

    def test_does_not_advance_on_invalid_capture(self):
        with (
            tempfile.TemporaryDirectory() as directory,
            patch("main.capture_image", return_value=b"bad image"),
            patch("main.advance_slide") as advance,
        ):
            output = Path(directory)
            with self.assertRaises(OSError):
                scan_slides(output, "http://example.test/advance", output, (2, 1), 4, 0)
            advance.assert_not_called()
            self.assertEqual(list(output.glob("run-*/slide-*.png")), [])

    def test_failed_advance_keeps_saved_slide_and_stops(self):
        slide = frame(0, 0)
        with (
            tempfile.TemporaryDirectory() as directory,
            patch("main.capture_image", return_value=slide) as capture,
            patch("main.advance_slide", side_effect=RuntimeError("Advance failed")) as advance,
        ):
            output = Path(directory)
            with self.assertRaisesRegex(RuntimeError, "Advance failed"):
                scan_slides(output, "http://example.test/advance", output, (2, 1), 4, 0)
            capture.assert_called_once()
            advance.assert_called_once()
            self.assertEqual(next(output.glob("run-*/slide-0001.png")).read_bytes(), slide)
