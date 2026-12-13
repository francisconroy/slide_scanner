"""Guide blank-marker calibration with a labeled Windows scanner magazine."""

import argparse
import math
import sys
import time
from itertools import accumulate
from pathlib import Path

from advance import DEFAULT_ADVANCE_URL, advance_slide
from image_comparison import central_brightness_histogram
from image_scan_tool import DEFAULT_EXE, open_image_scan_tool
from util import batch_directory

MIN_GAP = 5.0
MIN_SAMPLES = 3


def coverage_by_brightness(path: Path) -> list[float]:
    histogram = central_brightness_histogram(path)
    total = sum(histogram)
    return [100 * (count / total) for count in reversed(list(accumulate(reversed(histogram))))]


def recommend(slides: list[list[float]], blanks: list[list[float]]) -> tuple[int, float]:
    """Fit on all but the last sample of each label, then check those held out."""
    if min(len(slides), len(blanks)) < MIN_SAMPLES:
        raise ValueError(f"Need at least {MIN_SAMPLES} samples of each label")

    def limits(brightness: int) -> tuple[float, float]:
        return (
            max(sample[brightness] for sample in slides[:-1]),
            min(sample[brightness] for sample in blanks[:-1]),
        )

    def rank(brightness: int) -> tuple[float, int]:
        brightest_slide, dimmest_blank = limits(brightness)
        return dimmest_blank - brightest_slide, -abs(brightness - 235)

    brightness = max(range(1, 256), key=rank)
    brightest_slide, dimmest_blank = limits(brightness)
    if dimmest_blank - brightest_slide < MIN_GAP:
        raise RuntimeError(
            f"No reliable separation: best training gap is "
            f"{dimmest_blank - brightest_slide:.2f} percentage points "
            f"(need at least {MIN_GAP:g}). Check sample order or try a different blank."
        )
    coverage = round((brightest_slide + dimmest_blank) / 2, 2)
    print(f"At brightness {brightness}: training slides <= {brightest_slide:.2f}%, "
          f"training blanks >= {dimmest_blank:.2f}%.")
    slide_check, blank_check = slides[-1][brightness], blanks[-1][brightness]
    print(f"Held-out slide: {slide_check:.2f}%; held-out blank: {blank_check:.2f}%.")
    if not slide_check < coverage <= blank_check:
        raise RuntimeError("Held-out samples failed at the proposed threshold. Review the saved "
                           "images and repeat with more representative samples.")
    return brightness, coverage


def capture_samples(
    output: Path, executable: Path, advance_url: str, settle_seconds: float,
    slide_count: int, blank_count: int,
) -> tuple[list[Path], list[Path]]:
    slides: list[Path] = []
    blanks: list[Path] = []
    with open_image_scan_tool(executable) as scanner:
        output.mkdir()
        for label, count, paths in (("slides", slide_count, slides), ("blanks", blank_count, blanks)):
            scanner.configure(output / label)
            for number in range(1, count + 1):
                print(f"Advancing to {label} sample {number}/{count}...", flush=True)
                advance_slide(advance_url)
                time.sleep(settle_seconds)
                path, _ = scanner.capture()
                if path in paths:
                    raise RuntimeError(f"ImageScanTool reused a sample filename: {path}")
                paths.append(path)
                print(f"Saved {path}", flush=True)
    return slides, blanks


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sample_directory", help="new directory name under the current working directory")
    parser.add_argument("--slides", type=int, default=3, help="number of bright normal slides (default: %(default)s)")
    parser.add_argument("--blanks", type=int, default=3, help="number of blank markers (default: %(default)s)")
    parser.add_argument("--exe", type=Path, default=DEFAULT_EXE, help="ImageScanTool executable")
    parser.add_argument("--advance-url", default=DEFAULT_ADVANCE_URL)
    parser.add_argument("--settle-seconds", type=float, default=5,
                        help="seconds to wait after each advance (default: %(default)s)")
    args = parser.parse_args()

    if sys.platform != "win32":
        parser.error("ImageScanTool automation requires Windows")
    if min(args.slides, args.blanks) < MIN_SAMPLES:
        parser.error(f"--slides and --blanks must each be at least {MIN_SAMPLES}")
    if not math.isfinite(args.settle_seconds) or args.settle_seconds < 0:
        parser.error("--settle-seconds must be a finite, nonnegative number")
    try:
        output = batch_directory(args.sample_directory)
    except ValueError as error:
        parser.error(str(error))
    if output.exists() or output.is_symlink() or output.is_junction():
        parser.error(f"Sample directory already exists: {output}")

    print(f"Close ImageScanTool. Load {args.slides} bright normal slides followed by "
          f"{args.blanks} blanks in feed order.\n"
          "Position the magazine so the first advance loads the first normal slide.\n"
          f"The tool will advance {args.slides + args.blanks} times and keep all captures in {output}.")
    try:
        try:
            confirmation = input("Type START when the magazine is ready (anything else cancels): ")
        except EOFError:
            print("Calibration canceled: no confirmation received; the tray did not move.", file=sys.stderr)
            return 1
        if confirmation.strip().upper() != "START":
            print("Calibration canceled; the tray did not move.")
            return 0
        slides, blanks = capture_samples(
            output, args.exe, args.advance_url, args.settle_seconds, args.slides, args.blanks,
        )
        brightness, coverage = recommend(
            [coverage_by_brightness(path) for path in slides],
            [coverage_by_brightness(path) for path in blanks],
        )
    except KeyboardInterrupt:
        print("\nCalibration interrupted. Check the tray position before restarting.", file=sys.stderr)
        return 130
    except (OSError, RuntimeError) as error:
        print(f"Calibration stopped: {error}", file=sys.stderr)
        for note in getattr(error, "__notes__", ()):
            print(note, file=sys.stderr)
        return 1

    print(f"Recommended flags: --blank-brightness {brightness} --blank-coverage {coverage:g}")
    print("Check the saved sample labels, then use these flags on a short supervised batch "
          "with a bright slide followed by a blank before scanning unattended.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
