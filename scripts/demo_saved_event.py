"""Verify plate voting and event storage with a synthetic 25 FPS video."""

from __future__ import annotations

from pathlib import Path
from tempfile import mkdtemp

import cv2
import numpy as np

from run import _store_pass

from lpr.capture.stream import open_capture, read_frames
from lpr.recognition.validate import PlateVoter
from lpr.storage.database import Database
from lpr.storage.snapshots import PassRecorder

SOURCE_FPS = 25.0
FRAME_COUNT = 50
PLATE = "DEMO123"


def make_video(path: Path) -> None:
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), SOURCE_FPS, (320, 160))
    try:
        if not writer.isOpened():
            raise RuntimeError("Could not create the synthetic MP4")
        for index in range(FRAME_COUNT):
            frame = np.zeros((160, 320, 3), dtype=np.uint8)
            cv2.putText(frame, "SYNTHETIC STORAGE TEST", (12, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.55,
                        (230, 230, 230), 1)
            cv2.putText(frame, PLATE, (15 + 2 * index, 100), cv2.FONT_HERSHEY_SIMPLEX, 0.8,
                        (230, 230, 230), 2)
            writer.write(frame)
    finally:
        writer.release()


def main() -> None:
    output_root = Path("logs")
    output_root.mkdir(exist_ok=True)
    output = Path(mkdtemp(prefix="offline-demo-", dir=output_root))
    source = output / "synthetic_input.mp4"
    make_video(source)
    print("Offline storage demo using synthetic video and injected plate reads.", flush=True)
    voter = PlateVoter(r"^[A-Z0-9]{4,8}$", 3, "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789")
    database = Database(output / "lpr.sqlite")
    try:
        with open_capture(str(source)) as capture:
            source_fps = capture.get(cv2.CAP_PROP_FPS)
            recorder = PassRecorder(output / "clips", output / "snapshots", source_fps=source_fps)
            for index, frame in enumerate(read_frames(capture)):
                recorder.note_frame(frame, timestamp=index / recorder.fps)
                if index in (5, 10, 15):
                    vote = voter.add(1, PLATE)
                    if vote is not None:
                        recorder.start(vote, frame[70:115, 10:170])
                for event in recorder.observe({1} if index < 25 else set()):
                    _store_pass(database, event)
            for event in recorder.flush():
                _store_pass(database, event)
        rows = database.recent()
    finally:
        database.close()

    if len(rows) != 1:
        raise RuntimeError(f"Expected one saved event, found {len(rows)}")
    row = rows[0]
    if (row["plate"], row["track_id"], row["vote_count"], row["vote_total"]) != (PLATE, 1, 3, 3):
        raise RuntimeError(f"Unexpected database row: {row}")
    if cv2.imread(row["snapshot_path"]) is None:
        raise RuntimeError("Saved snapshot could not be decoded")
    with open_capture(row["clip_path"]) as clip:
        clip_fps = clip.get(cv2.CAP_PROP_FPS)
        clip_frames = sum(1 for _ in read_frames(clip))
    if abs(source_fps - SOURCE_FPS) > 0.05 or abs(clip_fps - source_fps) > 0.05 or clip_frames != FRAME_COUNT:
        raise RuntimeError(f"Unexpected video timing: source {source_fps}, clip {clip_fps}, {clip_frames} frames")

    print(f"SQLite event: {row['plate']}, track {row['track_id']}, {row['vote_count']}/{row['vote_total']} votes")
    print(f"Input: {source_fps:g} FPS | saved clip: {clip_fps:g} FPS, {clip_frames} frames")
    print("PASS: SQLite row, decodable snapshot, and decodable clip verified.")
    print(f"Evidence files: {output.resolve()}")


if __name__ == "__main__":
    main()
