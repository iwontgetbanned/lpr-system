# ISIN 499 Capstone | Status Report 8

**Caden Raleigh**

**Dr. Gerald Emerick**

**November 16, 2026**

**AI-Powered License Plate Recognition System**

**Team** Caden Raleigh and Ferris Farmer

## Accomplishments Last Week — Requirements

### 1. Project Lab Work

This week I focused on the part of the project I could test without the Reolink camera. The clip recorder was saving every event at 15 FPS, even when the input video ran at 25 FPS. I updated the runner to pass the source frame rate to the recorder. The recorder uses that rate for the saved MP4 and falls back to 15 FPS if the video source does not report a usable value. For prerecorded files, it uses the video timeline for the recording window so the amount of footage saved does not depend on how quickly the computer processes it.

I also added an offline demo that generates a short test video and feeds three matching plate reads into the existing voting code. The confirmed test plate, `DEMO123`, produced one SQLite record with 3/3 votes, a JPEG snapshot that decoded successfully, and a playable 50-frame clip that preserved the input's 25 FPS. This gives us a repeatable way to check what happens after a plate is confirmed.

### Project Team Meeting Summary

[Add the actual meeting date, time, attendance, and discussion if a meeting took place. Add Ferris's work only if you can confirm it.]

### 2. Other Activities Last Week

- Updated the README for the current YOLO11s weights, ByteTrack, fast-plate-ocr, and the road crop settings.
- Corrected the requirements file to install fast-plate-ocr, the OCR library the code uses.
- Ran the repository's test suite. Seven tests passed, including plate voting, crop coordinates, event storage, 25 FPS clip playback, and the 15 FPS fallback.

## Accomplishments Last Week

1. Fixed the hard-coded clip playback rate and verified the fix using 25 FPS prerecorded test footage.
2. Created a repeatable offline demo for the voting-to-storage workflow.
3. Verified that the same test event produced a SQLite row, a readable snapshot, and a readable video clip.
4. Updated the setup documentation and OCR dependency.

## Accomplishments Planned for Next Week

1. Collect labeled phone footage or camera recordings and start the planned evaluation of at least 30 U.S. plates. Record the expected and observed full plate text for each sample.
2. Add OCR diagnostic output so we can review the text and vote counts for each tracked plate.
3. Use the verified SQLite event record to start the recent-detections viewer and continue work on authenticated access.
4. Retest clip playback on recorded Fluent and Clear footage when those samples become available.

## Issues / Concerns

1. I did not have access to the live camera for this report, so live camera OCR and playback timing still need testing.
2. The offline demo used injected plate text. It verifies voting and event storage. The project's 80% full-plate accuracy target still requires a controlled test with labeled samples.
3. The November 16–22 plan calls for watchlist matching and the start of a dashboard. This week's work verified the storage workflow those features will use. Authentication, the dashboard, and watchlist matching are still pending.

## Current Project Status

The project has an integrated detection, tracking, and OCR pipeline. This week I verified how an accepted plate is saved under repeatable offline conditions and fixed clip playback for a 25 FPS source. The next recognition milestone is a labeled full-plate evaluation and a review of what OCR returns on hard-to-read crops.

## Screenshot Evidence to Capture

Run these commands from the updated repository. Keep the Windows taskbar visible with the date and clock. If it is hidden, open **Settings > Personalization > Taskbar > Taskbar behaviors** and clear **Automatically hide the taskbar**. Use **Win + PrtScn** to capture the desktop, or select the terminal and taskbar together with **Win + Shift + S**.

1. **Offline storage demo.** Run `python scripts/demo_saved_event.py`. Capture the output showing `DEMO123`, `3/3 votes`, `25 FPS`, `50 frames`, and `PASS`. Caption it “Synthetic 25 FPS test verified SQLite logging, snapshot decoding, and clip playback.”
2. **Saved evidence.** Open the evidence folder printed by the demo. Show `lpr.sqlite`, `synthetic_input.mp4`, and the `clips` and `snapshots` folders. Open the saved MP4 beside File Explorer if there is space. Capture it with the date and clock visible.
3. **Tests.** Run `python -m unittest discover -s tests -v` and capture the named test cases and the `Ran 7 tests` / `OK` summary.

## Technical Change Reference

- `scripts/run.py` and `src/lpr/capture/stream.py` read FPS from the capture already in use and pass frames on without opening a second connection.
- `src/lpr/storage/snapshots.py` uses the source FPS for the MP4 and frame limit and accepts prerecorded timestamps for its recording window.
- `scripts/demo_saved_event.py` generates an isolated test video and checks the resulting SQLite row and media.
- `tests/test_storage.py` checks playback rate and invalid-FPS fallback.
- `README.md` and `requirements.txt` document the actual detector and OCR setup.
