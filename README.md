# slide_scanner

## Scan a tray

Connect the USB microscope, start the slide advance server, and load the first
slide. On the Linux machine with the microscope, run:

```bash
uv run main.py
```

The script saves color PNGs in a new `scans/run-*/` directory on each run. After
saving each slide, it sends one GET request to
`http://slidescanner.lan:8080/advance`, then waits five seconds before capturing
again. If the new frame matches the **previously saved slide**, the run stops
without saving a duplicate or advancing again. If an
advance fails, the script stops without retrying: check the slide position before
restarting, since the motor may have moved even if the response was lost.

The script prints the average RGB difference between thumbnails on a 0-255
scale. A difference of 4 or less counts as a repeat by default. Lower
`--duplicate-threshold` if similar slides stop the run early, or raise it if
the same slide isn't detected. Increase `--settle-seconds` if the next capture
happens before the slide settles.

Capture uses FFmpeg with Video4Linux2, requesting **1184x1600**, the highest
mode the Maginon FS-500 (`0c45:6353`) exposes over standard USB video. Its
[datasheet](https://downloads.maginon.de/download/scanner-fs-500/) specifies a
5 MP sensor, but the connected unit advertises only 592x392 and 1184x1600 for
video and 1184x1600 for still capture. In the larger mode the FS-500 labels
its data YUYV, but the bytes are a BGGR sensor mosaic. The script decodes
that mosaic to a **2368x1600** color PNG without resizing it. The 592x392
mode uses standard YUYV decoding. To save a test image without moving the magazine, run
`uv run main.py --capture-only test.png`.

For a different camera, use `--device /dev/videoN` and select one of its native
modes with `--resolution WIDTHxHEIGHT`. If installed,
`v4l2-ctl --device /dev/videoN --list-formats-ext` lists those modes.

## Test ImageScanTool on Windows

Close ImageScanTool before running the test. The test refuses to start if
ImageScanTool is already running, then launches and closes its own instance.

```powershell
uv run .\scanner_tool_automation_test.py                    # capture the loaded slide
uv run .\scanner_tool_automation_test.py batch-001 --advance-first
```

Use `--advance-first` if a blank is loaded and one tray advance will load the
first slide of the batch. The test sends exactly one advance request before
waiting five seconds and taking the snapshot. If the request fails, it stops
without retrying; check the tray position before restarting. Without the flag
the tray doesn't move.

The test selects **Slide** and saves to the current directory, or to a
subfolder named by the batch identifier. It verifies a readable image was
written by the fresh app instance; it does not inspect Live View or reject
white frames. Use `--inspect` to list controls without capturing.

## Planned Windows integration in `main.py`

The current `main.py` still captures through FFmpeg/V4L2 on Linux. It shares
`advance.py` with the smoke test, and delegates duplicate detection and
notification delivery to `image_comparison.py` and `notifications.py`.
The planned Windows path will use the same `image_scan_tool.py` module as the
smoke test. `main.py` will coordinate batch directories, tray movement,
settling, end-of-batch detection, and notifications; the scanner module will
only operate ImageScanTool and return verified image files.

1. **Start one scanner session.** Refuse to run if ImageScanTool is already
   running. Start a fresh instance, select **Slide**, and configure its save
   location to the current working directory plus the supplied
   `batch_identifier`.
2. **Load the first slide.** Send one advance request before taking any
   snapshot. The gate may hold a blank from the previous batch at startup, so
   do not capture it or classify it as the end marker. Wait five seconds
   after the successful advance.
3. **Capture and check each slide.** Press **Snapshot**, then **Save**; the
   snapshot alone does not write a file. Wait for one readable saved image
   and check that file for a near-white marker. Calibrate the check against
   real blanks and bright normal slides before relying on it. A confirmed
   marker should end the batch without another advance and should not be
   kept among the batch images. For a normal slide, keep the image, advance
   once, and wait five seconds before capturing again. Abort on capture or
   advance failure; do not automatically retry a move.
4. **Reuse the session.** Keep ImageScanTool open for the whole batch. For
   multiple batches in one run, switch to the next batch's save directory
   and repeat the initial advance once the next magazine is ready. Close
   only the automation-owned instance when the run finishes or fails.

The first version will check the saved files rather than depend on reading
the GUI's Live View. A readable file confirms that Save produced an image,
not that the camera was streaming correctly before the first advance.

## Notifications

Run `uv run main.py --notifications` to receive completion and failure
notifications through ntfy.sh. Subscribe to the URL printed at startup.
The first enabled run creates a `fconroy_slide_scanner_notifications_xxxxxx`
topic with six random hexadecimal digits and saves it to `ntfy-topic` in the
current working directory. Later runs with `--notifications` from the same
directory reuse that file.

Public ntfy.sh topics are not private. Notifications contain only the run
status, not images, paths, or error details. A delivery error is logged
without changing the scan's exit code.
