"""Camera crops are stored as fractions and passes can be filtered."""

import sys
import tempfile
import unittest
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from lpr.config import detector_choices, detector_path, load_cameras, normalize_crop, public_host, save_camera_crop
from lpr.storage.database import Database


class DetectorChoiceTests(unittest.TestCase):
    def test_plate_weights_are_listed(self):
        names = {item["name"]: item["label"] for item in detector_choices()}
        self.assertEqual(names["plate_detector.pt"], "YOLO11n")
        self.assertEqual(names["plate_yolo11s.pt"], "YOLO11s")

    def test_other_files_are_rejected(self):
        with self.assertRaises(KeyError):
            detector_path("../.env")


class CameraConfigTests(unittest.TestCase):
    def test_crop_is_clamped_to_the_frame(self):
        self.assertEqual(normalize_crop((1.4, -0.2, 0.2, 0.9)), (0.2, 0.0, 1.0, 0.9))

    def test_crop_keeps_a_minimum_size(self):
        left, top, right, bottom = normalize_crop((0.5, 0.5, 0.5, 0.5))
        self.assertGreaterEqual(right - left, 0.02)
        self.assertGreaterEqual(bottom - top, 0.02)

    def test_host_hides_credentials(self):
        self.assertEqual(public_host("rtsp://user:secret@192.168.1.162:554/live"), "192.168.1.162:554")

    def test_saved_crop_reloads_for_that_camera(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "cameras.yaml"
            path.write_text(
                yaml.safe_dump(
                    {
                        "cameras": [
                            {"name": "Primary", "source": "demo.mp4", "crop": [0.1, 0.1, 0.2, 0.2]},
                            {"name": "Second", "source": "other.mp4"},
                        ]
                    }
                ),
                encoding="utf-8",
            )
            save_camera_crop("Primary", (0.2, 0.3, 0.6, 0.8), path)
            cameras = {camera.name: camera for camera in load_cameras(path)}
            self.assertEqual(cameras["Primary"].crop, (0.2, 0.3, 0.6, 0.8))
            self.assertEqual(cameras["Second"].name, "Second")


class PassSearchTests(unittest.TestCase):
    def test_plate_filter_and_camera_name(self):
        with tempfile.TemporaryDirectory() as folder:
            database = Database(Path(folder) / "lpr.sqlite")
            database.insert("ESZ107", 1, 1, 1, "c.mp4", "s.jpg", "20261103_121501", camera="Primary")
            database.insert("EKY1893", 2, 1, 1, "d.mp4", "t.jpg", "20261103_121844", camera="Second")
            matches = database.recent(plate="esz")
            row = database.get(matches[0]["id"])
            database.close()
            self.assertEqual(len(matches), 1)
            self.assertEqual(row["plate"], "ESZ107")
            self.assertEqual(row["camera"], "Primary")

    def test_older_database_gains_a_camera_column(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "lpr.sqlite"
            import sqlite3

            connection = sqlite3.connect(path)
            connection.execute(
                """
                CREATE TABLE passes (
                    id INTEGER PRIMARY KEY,
                    plate TEXT NOT NULL,
                    track_id INTEGER,
                    vote_count INTEGER,
                    vote_total INTEGER,
                    seen_at TEXT NOT NULL,
                    clip_path TEXT,
                    snapshot_path TEXT
                )
                """
            )
            connection.commit()
            connection.close()
            database = Database(path)
            database.insert("ESZ107", 1, 1, 1, "c.mp4", "s.jpg", seen_at="20261103_121501", camera="Primary")
            row = database.recent()[0]
            database.close()
            self.assertEqual(row["camera"], "Primary")
