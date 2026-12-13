"""Capture one loaded slide with ImageScanTool on Windows."""

import argparse
from pathlib import Path
import sys
import time

from advance import DEFAULT_ADVANCE_URL, advance_slide
from image_scan_tool import DEFAULT_EXE, open_image_scan_tool
from util import batch_directory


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
    try:
        output = batch_directory(args.batch_identifier)
    except ValueError as error:
        parser.error(str(error))

    try:
        with open_image_scan_tool(args.exe) as scanner:
            if args.inspect:
                scanner.print_controls()
                return 0
            scanner.configure(output)
            if args.advance_first:
                advance_slide(args.advance_url)
            print(f"Waiting 5 seconds before capturing the loaded slide into {output}", flush=True)
            time.sleep(5)
            path, (width, height) = scanner.capture()
            print(f"Saved {path} ({width}x{height})")
    except (OSError, RuntimeError) as error:
        print(f"ImageScanTool test failed: {error}", file=sys.stderr)
        for note in getattr(error, "__notes__", ()):
            print(note, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
