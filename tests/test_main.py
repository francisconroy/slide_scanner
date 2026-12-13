import tempfile
import unittest
from contextlib import chdir
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from threading import Thread
from unittest.mock import Mock, call, patch

from PIL import Image

from advance import advance_slide
from image_comparison import near_white_fraction
from main import main, scan_windows_batches
from notifications import load_notification_topic, notify


class NotificationTests(unittest.TestCase):
    def test_creates_topic_once_and_reuses_it(self):
        with (
            tempfile.TemporaryDirectory() as directory,
            chdir(directory),
            patch("notifications.secrets.token_hex", return_value="ab123f") as token_hex,
        ):
            topic = load_notification_topic()
            self.assertEqual(topic, "fconroy_slide_scanner_notifications_ab123f")
            path = Path(directory) / "ntfy-topic"
            self.assertEqual(path.read_text().strip(), topic)
            self.assertEqual(load_notification_topic(), topic)
            token_hex.assert_called_once_with(3)

    def test_posts_to_ntfy(self):
        with patch("notifications.HTTPSConnection") as https:
            response = https.return_value.getresponse.return_value.__enter__.return_value
            response.status = 200
            notify("example_topic", "Scan finished")
            https.assert_called_once_with("ntfy.sh", timeout=5)
            https.return_value.request.assert_called_once_with(
                "POST", "/example_topic", body=b"Scan finished",
                headers={"Content-Type": "text/plain; charset=utf-8"},
            )

    def test_cli_notifies_on_completion_and_failed_advance_when_enabled(self):
        for args, error, expected in [
            ([], None, 0),
            (["--notifications"], None, 0),
            (["--notifications"], RuntimeError("Advance failed (HTTP 503)"), 1),
        ]:
            with (
                self.subTest(args=args, error=error),
                patch("sys.argv", ["main.py", "batch-001", *args]),
                patch("main.sys.platform", "win32"),
                patch("main.scan_windows_batches", side_effect=error),
                patch("main.load_notification_topic", return_value="example_topic") as load,
                patch("main.notify") as send,
            ):
                self.assertEqual(main(), expected)
                if not args:
                    load.assert_not_called()
                    send.assert_not_called()
                else:
                    load.assert_called_once_with()
                    send.assert_called_once()
                    topic, message = send.call_args.args
                    self.assertEqual(topic, "example_topic")
                    self.assertIn("error" if error else "successfully", message)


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


class BlankMarkerTests(unittest.TestCase):
    def test_counts_only_near_white_pixels_inside_the_crop(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "slide.png"
            image = Image.new("RGB", (10, 10))
            image.paste((235, 235, 235), (1, 1, 9, 9))
            image.paste((255, 255, 234), (1, 1, 5, 9))
            image.save(path)
            self.assertEqual(near_white_fraction(path, 235), 0.5)


class ScanWindowsBatchesTests(unittest.TestCase):
    def test_cli_places_batches_under_scans_in_the_working_directory(self):
        with (
            tempfile.TemporaryDirectory() as directory,
            chdir(directory),
            patch("sys.argv", ["main.py", "one", "two"]),
            patch("main.sys.platform", "win32"),
            patch("main.scan_windows_batches") as scan,
        ):
            self.assertEqual(main(), 0)
            self.assertEqual(scan.call_args.args[0], [
                Path.cwd() / "scans" / "one",
                Path.cwd() / "scans" / "two",
            ])

    def test_reuses_session_advances_before_each_capture_and_keeps_markers(self):
        steps = Mock()
        colors = iter([(250, 250, 200), (255, 255, 255)] * 2)

        with tempfile.TemporaryDirectory() as directory:
            batches = [Path(directory) / "scans" / name for name in ("one", "two")]
            exe = Path("ImageScanTool.exe")
            url = "http://example.test/advance"
            output = batches[0]

            def configure(path):
                nonlocal output
                output = path
                output.mkdir()

            def capture():
                color = next(colors)
                path = output / ("blank.jpg" if color == (255, 255, 255) else "slide.jpg")
                Image.new("RGB", (10, 10), color).save(path)
                return path, (10, 10)

            steps.configure.side_effect = configure
            steps.capture.side_effect = capture
            with (
                patch("main.open_image_scan_tool") as session,
                patch("main.advance_slide", steps.advance),
                patch("main.time.sleep", steps.settle),
                patch("builtins.input", steps.confirm),
            ):
                session.return_value.__enter__.return_value = steps
                scan_windows_batches(batches, exe, url, 5, 235, 95)

            session.assert_called_once_with(exe)
            session.return_value.__exit__.assert_called_once_with(None, None, None)
            cycle = [call.advance(url), call.settle(5), call.capture()]
            self.assertEqual(steps.mock_calls, [
                call.configure(batches[0]), *cycle, *cycle,
                call.confirm("Load batch two and press Enter when ready (Ctrl+C to stop): "),
                call.configure(batches[1]), *cycle, *cycle,
            ])
            for batch in batches:
                self.assertEqual({path.name for path in batch.iterdir()}, {"slide.jpg", "blank.jpg"})

    def test_failed_first_advance_never_captures_or_retries(self):
        with (
            tempfile.TemporaryDirectory() as directory,
            patch("main.open_image_scan_tool") as session,
            patch("main.advance_slide", side_effect=RuntimeError("Advance failed")) as advance,
            patch("main.time.sleep") as settle,
        ):
            output = Path(directory) / "batch"
            scanner = session.return_value.__enter__.return_value
            with self.assertRaisesRegex(RuntimeError, "Advance failed"):
                scan_windows_batches([output], Path("scanner.exe"), "http://example.test", 5, 235, 95)
            advance.assert_called_once()
            settle.assert_not_called()
            scanner.capture.assert_not_called()
            session.return_value.__exit__.assert_called_once()

    def test_rejects_nonempty_batch_before_opening_scanner(self):
        with tempfile.TemporaryDirectory() as directory, patch("main.open_image_scan_tool") as session:
            output = Path(directory)
            (output / "existing.jpg").touch()
            with self.assertRaisesRegex(RuntimeError, "new or empty"):
                scan_windows_batches([output], Path("scanner.exe"), "http://example.test", 5, 235, 95)
            session.assert_not_called()
