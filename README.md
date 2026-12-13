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
to `.\scans\batch-001` under the current working directory. The `scans`
directory is created if needed, and batch directories must be new or empty.
It advances once before the first capture and waits five
seconds after each successful advance, then presses **Snapshot** and **Save**.
It checks the saved image, not Live View. A blank marker ends the batch
without another advance, and the marker image is kept in the batch directory.
The script prints the marker's filename so you can review or delete it later.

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

1. **Prepare the magazine.** With ImageScanTool closed, load three bright
   normal slides (including slides with large white areas), then three of
   your actual blanks, in feed order. Position the tray so the first advance
   loads the first normal slide. Use the same scanner settings as a real batch.
2. **Run the calibration tool** with a new sample directory name. Use
   `--slides` and `--blanks` for larger sample sets (at least three of each).

   ```powershell
   uv run .\calibrate_blank_marker.py calibration-001
   ```

3. **Confirm the load order and type `START`.** The tool advances once per
   sample, waits five seconds by default, and saves each image under
   `calibration-001\slides` or `calibration-001\blanks`. It stops after the
   requested number of samples without advancing past the last blank. If an
   advance fails, it stops without retrying; check the tray position before
   restarting with a new sample directory.
4. **Review the recommendation.** The tool uses the same crop and pixel
   criteria as `main.py`. It picks the brightness with the largest coverage
   gap and sets the coverage threshold halfway between the two groups. It
   won't recommend settings unless the training gap is at least five
   percentage points and the last sample of each group (held out of training)
   is classified correctly. Check that the saved images match their labels.
   If calibration fails, review the samples or try a different blank.
5. **Verify on a short, supervised batch.** Put a bright slide before a blank
   and run `main.py` with the printed flags and a new batch name. Confirm that
   both images are kept, the blank is reported as the marker, and the tray
   stops on it.
   Recalibrate if you change blanks or scanner settings.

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
