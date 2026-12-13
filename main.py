import argparse
import math
import sys
import time
from pathlib import Path

from advance import DEFAULT_ADVANCE_URL, advance_slide
from image_comparison import near_white_fraction
from image_scan_tool import DEFAULT_EXE, open_image_scan_tool
from notifications import load_notification_topic, notify
from util import batch_directory


def scan_windows_batches(
    directories: list[Path],
    executable: Path,
    advance_url: str,
    settle_seconds: float,
    blank_brightness: int,
    blank_coverage: float,
) -> None:
    def check_destination(output: Path) -> None:
        if output.is_symlink() or output.is_junction() or (
            output.exists() and (not output.is_dir() or any(output.iterdir()))
        ):
            raise RuntimeError(f"Batch destination must be a new or empty local directory: {output}")

    for output in directories:
        check_destination(output)

    with open_image_scan_tool(executable) as scanner:
        for index, output in enumerate(directories):
            if index:
                try:
                    input(f"Load batch {output.name} and press Enter when ready (Ctrl+C to stop): ")
                except EOFError as error:
                    raise RuntimeError("Cannot confirm that the next batch is loaded.") from error
                check_destination(output)
            output.parent.mkdir(parents=True, exist_ok=True)
            scanner.configure(output)
            print(f"Saving slides to {output}", flush=True)

            while True:
                advance_slide(advance_url)
                time.sleep(settle_seconds)
                path, (width, height) = scanner.capture()
                coverage = 100 * near_white_fraction(path, blank_brightness)
                if coverage >= blank_coverage:
                    print(
                        f"Blank marker detected ({coverage:.1f}% near white); "
                        f"kept {path.name}. Batch complete.",
                        flush=True,
                    )
                    break
                print(f"Saved {path.name} ({width}x{height}, {coverage:.1f}% near white)", flush=True)


def main() -> int:
    parser = argparse.ArgumentParser(description="Scan slide batches with ImageScanTool on Windows.")
    parser.add_argument("batch_identifiers", nargs="+", metavar="BATCH",
                        help="batch directories under scans in the current working directory")
    parser.add_argument("--exe", type=Path, default=DEFAULT_EXE, help="ImageScanTool executable")
    parser.add_argument("--blank-brightness", type=int, default=235,
                        help="minimum RGB channel value for a near-white pixel (default: %(default)s)")
    parser.add_argument("--blank-coverage", type=float, default=95,
                        help="percentage of the central crop that must be near white (default: %(default)s)")
    parser.add_argument("--advance-url", default=DEFAULT_ADVANCE_URL)
    parser.add_argument("--settle-seconds", type=float, default=5,
                        help="seconds to wait after advancing before capturing (default: %(default)s)")
    parser.add_argument("--notifications", action="store_true",
                        help="send ntfy.sh notifications when the run finishes or fails")
    args = parser.parse_args()

    if sys.platform != "win32":
        parser.error("ImageScanTool automation requires Windows")
    if not 1 <= args.blank_brightness <= 255:
        parser.error("--blank-brightness must be between 1 and 255")
    if not 0 < args.blank_coverage <= 100:
        parser.error("--blank-coverage must be greater than 0 and at most 100")
    if not math.isfinite(args.settle_seconds) or args.settle_seconds < 0:
        parser.error("--settle-seconds must be a finite, nonnegative number")
    try:
        directories = [batch_directory(batch, parent=Path("scans")) for batch in args.batch_identifiers]
    except ValueError as error:
        parser.error(str(error))
    if len({path.name.casefold() for path in directories}) != len(directories):
        parser.error("batch identifiers must be distinct")

    topic = None
    if args.notifications:
        try:
            topic = load_notification_topic()
        except (OSError, ValueError) as exc:
            print(f"Could not set up ntfy notifications: {exc}", file=sys.stderr)
            return 1
        print(f"Subscribe to https://ntfy.sh/{topic}", flush=True)

    try:
        scan_windows_batches(
            directories, args.exe, args.advance_url, args.settle_seconds,
            args.blank_brightness, args.blank_coverage,
        )
    except KeyboardInterrupt:
        print("\nInterrupted. Check the slide position before restarting.", file=sys.stderr)
        return 130
    except (OSError, RuntimeError) as exc:
        print(f"Scan stopped: {exc}", file=sys.stderr)
        for note in getattr(exc, "__notes__", ()):
            print(note, file=sys.stderr)
        if topic is not None:
            notify(topic, "Slide scanner stopped with an error. Check the scanner console.")
        return 1
    if topic is not None:
        notify(topic, "Slide scanner finished successfully.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
