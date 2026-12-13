# slide_scanner

## Scan a tray on Windows

Connect the scanner, start the slide advance server, and load the magazine
with a blank at the end. Position it so one advance will load the first
slide; a blank can be in the gate at startup. Close any running copy of
ImageScanTool, then run in an interactive Windows desktop session:

```powershell
uv run .\main.py batch-001
```

The script starts its own ImageScanTool instance, selects **Slide**, and saves
to `.\batch-001` under the current working directory. Batch directories must
be new or empty. It advances once before the first capture and waits five
seconds after each successful advance, then presses **Snapshot** and **Save**.
It checks the saved image, not Live View. A blank marker ends the batch
without another advance, and the marker image is removed.

By default, the marker must have at least 95% of pixels in the central crop
(the middle 80% of each dimension) at or above 235 in **all three** RGB
channels. Calibrate `--blank-brightness` and `--blank-coverage` against your
blanks and bright normal slides before scanning unattended (see
[Calibrate the blank marker](#calibrate-the-blank-marker)). If an advance
fails, the script stops without retrying. Check the tray position before
restarting because the motor may have moved despite a lost response.

Pass multiple identifiers (for example, `uv run .\main.py batch-001 batch-002`)
to keep the same ImageScanTool instance open across batches. The script prompts
you to load each subsequent magazine before advancing. It closes only the
instance it launched when the run finishes or fails. Use `--exe` for a
non-default ImageScanTool installation and `--advance-url` for a different
advance server.

## Test ImageScanTool on Windows

Close ImageScanTool before running the test. The test refuses to start if
ImageScanTool is already running, then launches and closes its own instance.

```powershell
uv run python -m tests.scanner_tool_automation_test                    # capture the loaded slide
uv run python -m tests.scanner_tool_automation_test batch-001 --advance-first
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

Run the automated tests from the repository root with
`uv run python -m unittest discover`. They do not operate the hardware.

## Calibrate the blank marker

1. **Capture labeled samples.** With ImageScanTool closed, load each sample
   into the gate before running the smoke test. Capture several of the blanks
   you intend to use and several of your brightest normal slides, especially
   ones with large white areas. Use the same scanner settings as a real batch.
   Repeat the appropriate command for each sample; without `--advance-first`,
   the smoke test doesn't move the tray or discard blank images.

   ```powershell
   uv run .\scanner_tool_automation_test.py calibration-blanks
   uv run .\scanner_tool_automation_test.py calibration-slides
   ```

2. **Measure near-white coverage.** From the repository directory, run the
   following in PowerShell. It uses the same scoring function as `main.py`
   and only reads the sample files.

   ```powershell
   @'
   from pathlib import Path
   from image_comparison import near_white_fraction

   for brightness in (225, 235, 245):
       print(f"Brightness {brightness}")
       for folder in ("calibration-blanks", "calibration-slides"):
           for path in sorted(Path(folder).glob("*.jpg")):
               print(f"  {path}: {100 * near_white_fraction(path, brightness):.2f}%")
   '@ | uv run python -
   ```

3. **Choose thresholds with a margin.** Pick the brightness value that gives
   the clearest separation between the lowest-scoring blank and the
   highest-scoring normal slide. Set `--blank-coverage` between those scores.
   For example, if at brightness 235 every blank scores at least 98% and
   no normal slide exceeds 91%, use 95%. A score **at or above** the coverage
   threshold counts as a blank. If the scores overlap, try other brightness
   values or a different blank; don't scan unattended without a clear gap.

4. **Verify on a short, supervised batch.** Include a bright normal slide and
   end with a blank. Use a new batch name and confirm the bright slide is kept,
   the blank is discarded, and the tray doesn't advance past it. Recalibrate
   if you change the blanks or scanner settings.

   ```powershell
   uv run .\main.py calibration-check --blank-brightness 235 --blank-coverage 95
   ```

## Notifications

Run `uv run .\main.py batch-001 --notifications` to receive completion and failure
notifications through ntfy.sh. Subscribe to the URL printed at startup.
The first enabled run creates a `fconroy_slide_scanner_notifications_xxxxxx`
topic with six random hexadecimal digits and saves it to `ntfy-topic` in the
current working directory. Later runs with `--notifications` from the same
directory reuse that file.

Public ntfy.sh topics are not private. Notifications contain only the run
status, not images, paths, or error details. A delivery error is logged
without changing the scan's exit code.
