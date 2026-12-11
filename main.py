import argparse
import math
import subprocess
import sys
import time
from contextlib import closing
from http.client import HTTPConnection, HTTPException, HTTPSConnection
from io import BytesIO
from itertools import count
from pathlib import Path
from tempfile import mkdtemp
from urllib.parse import urlsplit

from imageio_ffmpeg import get_ffmpeg_exe
from PIL import Image, ImageChops, ImageStat

from notifications import load_notification_topic, notify


DEFAULT_DEVICE = Path("/dev/v4l/by-id/usb-Winmax_Corp._USB_Microscope-video-index0")
DEFAULT_ADVANCE_URL = "http://slidescanner.lan:8080/advance"
DEFAULT_RESOLUTION = (1184, 1600)


def is_fs500(device: Path) -> bool:
    video_device = device.resolve().name
    usb_device = Path("/sys/class/video4linux") / video_device / "device" / ".."
    try:
        return (
            (usb_device / "idVendor").read_text().strip(),
            (usb_device / "idProduct").read_text().strip(),
        ) == ("0c45", "6353")
    except FileNotFoundError:
        return False


def capture_image(device: Path, resolution: tuple[int, int]) -> bytes:
    width, height = resolution
    ffmpeg = [get_ffmpeg_exe(), "-hide_banner", "-loglevel", "error", "-nostdin"]
    capture = [
        *ffmpeg, "-f", "v4l2", "-video_size", f"{width}x{height}", "-i", str(device),
        "-frames:v", "1",
    ]
    png_output = ["-pix_fmt", "rgb24", "-c:v", "png", "-f", "image2pipe", "pipe:1"]
    if resolution == DEFAULT_RESOLUTION and is_fs500(device):
        # The FS-500 labels this mode YUYV, but each byte is one BGGR sensor sample.
        raw = subprocess.run(
            [*capture, "-c:v", "copy", "-f", "rawvideo", "pipe:1"],
            check=True, stdout=subprocess.PIPE, timeout=30,
        ).stdout
        expected_bytes = width * height * 2
        if len(raw) != expected_bytes:
            raise RuntimeError(
                f"FS-500 returned {len(raw)} raw bytes instead of {expected_bytes}."
            )
        width *= 2
        capture = [
            *ffmpeg, "-f", "rawvideo", "-pixel_format", "bayer_bggr8",
            "-video_size", f"{width}x{height}", "-i", "pipe:0", "-frames:v", "1",
        ]
    else:
        raw = None

    png = subprocess.run(
        [*capture, *png_output], input=raw, check=True, stdout=subprocess.PIPE, timeout=30,
    ).stdout
    with Image.open(BytesIO(png), formats=["PNG"]) as image:
        if image.size != (width, height):
            raise RuntimeError(
                f"Camera returned {image.width}x{image.height} instead of {width}x{height}; "
                "choose a supported --resolution."
            )
    return png


def comparison_thumbnail(png: bytes) -> Image.Image:
    with Image.open(BytesIO(png), formats=["PNG"]) as image:
        return image.convert("RGB").resize((128, 128), Image.Resampling.LANCZOS)


def frame_difference(previous: Image.Image, current: Image.Image) -> float:
    return sum(ImageStat.Stat(ImageChops.difference(previous, current)).mean) / 3


def parse_resolution(value: str) -> tuple[int, int]:
    try:
        width, height = map(int, value.lower().split("x"))
        if width > 0 and height > 0:
            return width, height
    except ValueError:
        pass
    raise argparse.ArgumentTypeError("expected WIDTHxHEIGHT with positive dimensions")


def advance_slide(url: str) -> None:
    try:
        endpoint = urlsplit(url)
        if endpoint.scheme not in ("http", "https") or not endpoint.hostname:
            raise ValueError("advance URL must be an absolute HTTP or HTTPS URL")

        connection = HTTPSConnection if endpoint.scheme == "https" else HTTPConnection
        target = endpoint.path or "/"
        if endpoint.query:
            target += f"?{endpoint.query}"
        with closing(connection(endpoint.hostname, endpoint.port, timeout=30)) as client:
            client.request("GET", target)
            with client.getresponse() as response:
                status = response.status
    except (OSError, HTTPException, ValueError) as exc:
        raise RuntimeError(
            f"Advance failed ({exc}). Check the slide position before restarting."
        ) from exc
    if status != 200:
        raise RuntimeError(f"Advance failed (HTTP {status}). Check the slide position before restarting.")


def scan_slides(
    device: Path,
    advance_url: str,
    output_dir: Path,
    resolution: tuple[int, int],
    duplicate_threshold: float,
    settle_seconds: float,
) -> None:
    device = device.resolve(strict=True)
    output_dir.mkdir(parents=True, exist_ok=True)
    run_dir = Path(mkdtemp(prefix="run-", dir=output_dir))
    print(f"Saving slides to {run_dir}", flush=True)

    previous = None
    for number in count(1):
        png = capture_image(device, resolution)
        current = comparison_thumbnail(png)
        detail = ""
        if previous is not None:
            difference = frame_difference(previous, current)
            detail = f" (difference from previous slide: {difference:.2f})"
            if difference <= duplicate_threshold:
                print(f"Previous slide detected again{detail}; stopping.", flush=True)
                return

        path = run_dir / f"slide-{number:04d}.png"
        path.write_bytes(png)
        print(f"Saved {path.name}{detail}", flush=True)
        previous = current
        advance_slide(advance_url)
        time.sleep(settle_seconds)


def main() -> int:
    parser = argparse.ArgumentParser(description="Scan slides until the previous slide appears again.")
    parser.add_argument("--device", type=Path, default=DEFAULT_DEVICE, help="V4L camera device path")
    parser.add_argument("--advance-url", default=DEFAULT_ADVANCE_URL)
    parser.add_argument("--output-dir", type=Path, default=Path("scans"))
    parser.add_argument("--resolution", type=parse_resolution, default=DEFAULT_RESOLUTION, metavar="WIDTHxHEIGHT")
    parser.add_argument("--duplicate-threshold", type=float, default=4, help="maximum difference between repeats (0-255)")
    parser.add_argument(
        "--settle-seconds", type=float, default=5,
        help="seconds to wait after advancing before capturing (default: %(default)s)",
    )
    parser.add_argument("--capture-only", type=Path, metavar="PNG", help="save one frame without advancing")
    parser.add_argument("--notifications", action="store_true", help="send ntfy.sh notifications when the run finishes or fails")
    args = parser.parse_args()

    if not 0 <= args.duplicate_threshold <= 255:
        parser.error("--duplicate-threshold must be between 0 and 255")
    if not math.isfinite(args.settle_seconds) or args.settle_seconds < 0:
        parser.error("--settle-seconds must be a finite, nonnegative number")

    topic = None
    if args.notifications:
        try:
            topic = load_notification_topic()
        except (OSError, ValueError) as exc:
            print(f"Could not set up ntfy notifications: {exc}", file=sys.stderr)
            return 1
        print(f"Subscribe to https://ntfy.sh/{topic}", flush=True)

    try:
        if args.capture_only is not None:
            png = capture_image(args.device.resolve(strict=True), args.resolution)
            with args.capture_only.open("xb") as file:
                file.write(png)
            with Image.open(BytesIO(png)) as image:
                width, height = image.size
            print(f"Saved {args.capture_only} ({width}x{height})")
        else:
            scan_slides(
                args.device, args.advance_url, args.output_dir,
                args.resolution, args.duplicate_threshold, args.settle_seconds,
            )
    except KeyboardInterrupt:
        print("\nInterrupted. Check the slide position before restarting.", file=sys.stderr)
        return 130
    except (OSError, subprocess.SubprocessError, RuntimeError) as exc:
        print(f"Scan stopped: {exc}", file=sys.stderr)
        if topic is not None:
            notify(topic, "Slide scanner stopped with an error. Check the scanner console.")
        return 1
    if topic is not None:
        notify(topic, "Slide scanner finished successfully.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
