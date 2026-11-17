"""A confirmed plate is stored with a clip after the track leaves."""

import sys
import tempfile
import unittest
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from lpr.recognition.validate import PlateVote
from lpr.storage.database import Database
from lpr.storage.snapshots import PassRecorder


class StorageTests(unittest.TestCase):
    def test_pass_is_saved_after_the_track_leaves(self):
        clock = {"t": 0.0}

        def now():
            return clock["t"]

        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            recorder = PassRecorder(
                root / "clips",
                root / "snapshots",
                pre_seconds=1.0,
                post_seconds=0.5,
                clock=now,
                source_fps=25.0,
            )
            frame = np.zeros((20, 40, 3), dtype=np.uint8)
            recorder.note_frame(frame)
            clock["t"] = 0.2
            recorder.note_frame(frame)
            vote = PlateVote(track_id=9, plate="ESZ107", count=3, total=3)
            recorder.start(vote, frame[0:8, 0:16])
            clock["t"] = 0.3
            recorder.note_frame(frame)
            self.assertEqual(recorder.observe({9}), [])
            clock["t"] = 1.0
            recorder.note_frame(frame)
            saved = recorder.observe(set())
            self.assertEqual(len(saved), 1)
            self.assertEqual(saved[0].plate, "ESZ107")
            self.assertTrue(Path(saved[0].clip_path).is_file())
            self.assertIsNotNone(cv2.imread(saved[0].snapshot_path))
            capture = cv2.VideoCapture(saved[0].clip_path)
            try:
                self.assertAlmostEqual(capture.get(cv2.CAP_PROP_FPS), 25.0, places=2)
                self.assertTrue(capture.read()[0])
            finally:
                capture.release()

            database = Database(root / "lpr.sqlite")
            row_id = database.insert(
                plate=saved[0].plate,
                track_id=saved[0].track_id,
                vote_count=saved[0].vote_count,
                vote_total=saved[0].vote_total,
                clip_path=saved[0].clip_path,
                snapshot_path=saved[0].snapshot_path,
                seen_at=saved[0].seen_at,
            )
            recent = database.recent()
            database.close()
            self.assertEqual(row_id, 1)
            self.assertEqual(recent[0]["plate"], "ESZ107")
            self.assertEqual(recent[0]["clip_path"], saved[0].clip_path)

    def test_missing_fps_uses_fallback(self):
        with tempfile.TemporaryDirectory() as folder:
            for invalid_fps in (0.0, -1.0, float("nan"), float("inf")):
                with self.subTest(source_fps=invalid_fps):
                    root = Path(folder)
                    recorder = PassRecorder(root / "clips", root / "snapshots", source_fps=invalid_fps)
                    self.assertEqual(recorder.fps, 15.0)


if __name__ == "__main__":
    unittest.main()
