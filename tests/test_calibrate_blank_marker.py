import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, call, patch

from PIL import Image

from calibrate_blank_marker import capture_samples, coverage_by_brightness, recommend
from image_comparison import near_white_fraction


class BlankCalibrationTests(unittest.TestCase):
    def test_scoring_matches_batch_scoring_and_recommends_separating_flags(self):
        with tempfile.TemporaryDirectory() as directory:
            results = []
            for value in (230, 240):
                path = Path(directory) / f"{value}.png"
                Image.new("RGB", (10, 10), (255, 255, value)).save(path)
                coverage = coverage_by_brightness(path)
                self.assertEqual(coverage, [
                    100 * near_white_fraction(path, brightness) for brightness in range(256)
                ])
                results.append(coverage)
            slides, blanks = results
            self.assertEqual(recommend([slides] * 3, [blanks] * 3), (235, 50.0))
            with self.assertRaisesRegex(RuntimeError, "No reliable separation"):
                recommend([slides] * 3, [slides] * 3)
            with self.assertRaisesRegex(RuntimeError, "Held-out samples failed"):
                recommend([slides, slides, blanks], [blanks] * 3)

    def test_advances_before_each_capture_and_stops_at_requested_count(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "samples"
            samples = [output / group / f"{number}.jpg"
                       for group in ("slides", "blanks") for number in range(3)]
            steps = Mock()
            steps.capture.side_effect = [(path, (10, 10)) for path in samples]
            with (
                patch("calibrate_blank_marker.open_image_scan_tool") as session,
                patch("calibrate_blank_marker.advance_slide", steps.advance),
                patch("calibrate_blank_marker.time.sleep", steps.wait),
            ):
                session.return_value.__enter__.return_value = steps
                self.assertEqual(capture_samples(output, Path("scanner.exe"), "url", 5, 3, 3),
                                 (samples[:3], samples[3:]))
            cycle = [call.advance("url"), call.wait(5), call.capture()]
            self.assertEqual(steps.mock_calls, [
                call.configure(output / "slides"), *cycle * 3,
                call.configure(output / "blanks"), *cycle * 3,
            ])
            session.return_value.__exit__.assert_called_once()

    def test_does_not_retry_or_capture_after_advance_failure(self):
        with (
            tempfile.TemporaryDirectory() as directory,
            patch("calibrate_blank_marker.open_image_scan_tool") as session,
            patch("calibrate_blank_marker.advance_slide", side_effect=RuntimeError("Advance failed")) as advance,
        ):
            with self.assertRaisesRegex(RuntimeError, "Advance failed"):
                capture_samples(Path(directory) / "samples", Path("scanner.exe"), "url", 5, 3, 3)
            advance.assert_called_once_with("url")
            session.return_value.__enter__.return_value.capture.assert_not_called()
            session.return_value.__exit__.assert_called_once()
