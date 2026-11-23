"""Run the plate loop on a video or camera and print one plate per track."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

os.environ.setdefault("OPENCV_FFMPEG_CAPTURE_OPTIONS", "rtsp_transport;tcp")

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import cv2

from lpr.capture.stream import open_capture, read_frames
from lpr.config import load_settings
from lpr.pipeline import Pipeline
from lpr.storage.database import Database
from lpr.storage.shots import DetectionShots
from lpr.storage.snapshots import PassRecorder
from lpr.utils.visualization import draw_tracks


def parse_args():
    parser = argparse.ArgumentParser(description="Read license plates from a video or camera.")
    parser.add_argument("--source", help="Video path, stream URL, or webcam index. Defaults to configs/cameras.yaml.")
    return parser.parse_args()


def resolve_source(raw: str):
    if raw.isdigit():
        return int(raw)
    path = Path(raw)
    if not path.is_file() and "://" not in raw:
        raise SystemExit(f"Source not found: {path}")
    return str(path) if path.is_file() else raw


def display_source(source) -> str:
    if not isinstance(source, str) or "://" not in source:
        return str(source)
    parts = urlsplit(source)
    if parts.username is None and parts.password is None:
        return source
    host = parts.hostname or ""
    if parts.port:
        host = f"{host}:{parts.port}"
    return urlunsplit((parts.scheme, host, parts.path, "", ""))


def main() -> None:
    args = parse_args()
    settings = load_settings()
    source = resolve_source(args.source or settings.source)
    with open_capture(source) as capture:
        run_capture(settings, source, capture)


def run_capture(settings, source, capture) -> None:
    pipeline = Pipeline(settings)
    database = Database(settings.database)
    live_stream = isinstance(source, str) and "://" in source
    video_file = isinstance(source, str) and not live_stream
    shots = DetectionShots(settings.detection_dir)
    recorder = PassRecorder(
        settings.clip_dir,
        settings.snapshot_dir,
        pre_seconds=settings.clip_pre_seconds,
        post_seconds=settings.clip_post_seconds,
        source_fps=capture.get(cv2.CAP_PROP_FPS),
    )
    print(f"Reading plates from {display_source(source)}")
    print("Press q in the video window to stop.")
    try:
        cv2.namedWindow("LPR", cv2.WINDOW_NORMAL)
        cv2.resizeWindow("LPR", 1280, 720)
        for index, frame in enumerate(read_frames(capture, retry=live_stream)):
            timestamp = index / recorder.fps if video_file else None
            recorder.note_frame(frame, timestamp=timestamp)
            locked, reads, detections, zone = pipeline.process(frame)
            active_ids = {detection.track_id for detection in detections if detection.track_id is not None}
            for track_id, text in reads:
                print(f"plate {text} (track {track_id})", flush=True)
            for vote in locked:
                print(f"confirmed track {vote.track_id}: {vote.plate} ({vote.count}/{vote.total})", flush=True)
                recorder.start(vote, pipeline.plate_crops.get(vote.track_id))
            for saved in recorder.observe(active_ids):
                _store_pass(database, saved)
            shown = draw_tracks(frame, detections, pipeline.labels, zone)
            shot = shots.capture(shown, detections, pipeline.labels)
            if shot is not None:
                print(f"shot {shot.plate} -> {shot.name}", flush=True)
            cv2.imshow("LPR", shown)
            if cv2.waitKey(1) & 0xFF == ord("q"):
                break
    finally:
        for saved in recorder.flush():
            _store_pass(database, saved)
        database.close()
        cv2.destroyAllWindows()


def _store_pass(database: Database, saved) -> None:
    database.insert(
        plate=saved.plate,
        track_id=saved.track_id,
        vote_count=saved.vote_count,
        vote_total=saved.vote_total,
        clip_path=saved.clip_path,
        snapshot_path=saved.snapshot_path,
        seen_at=saved.seen_at,
    )
    print(f"saved {saved.plate} -> {saved.clip_path}", flush=True)


if __name__ == "__main__":
    main()
