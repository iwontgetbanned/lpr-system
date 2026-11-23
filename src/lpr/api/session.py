"""Background camera loop for the web page."""

from __future__ import annotations

import os
import threading

os.environ.setdefault("OPENCV_FFMPEG_CAPTURE_OPTIONS", "rtsp_transport;tcp")

import cv2

from lpr.capture.stream import open_capture
from lpr.config import Camera, Settings, detector_choices, load_cameras, public_host, save_camera_crop, save_detector
from lpr.pipeline import Pipeline
from lpr.storage.database import Database
from lpr.storage.shots import DetectionShots
from lpr.storage.snapshots import PassRecorder
from lpr.utils.visualization import draw_tracks


def _coerce_source(source: str):
    if source.isdigit():
        return int(source)
    return source


class LiveSession:
    """Read one camera, publish the latest frame, and record confirmed passes."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.status = "stopped"
        self.detail = "Starting"
        self.active_name = ""
        self._lock = threading.Lock()
        self._frame_lock = threading.Lock()
        self._jpeg: bytes | None = None
        self._stop = threading.Event()
        self._generation = 0
        self._capture = None
        self._thread: threading.Thread | None = None
        self._pipeline: Pipeline | None = None
        self._database: Database | None = None
        self.shots = DetectionShots(settings.detection_dir)

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, name="lpr-capture", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._release_capture()
        if self._thread is not None:
            self._thread.join(timeout=2)
        if self._database is not None:
            self._database.close()
            self._database = None
        self.status = "stopped"
        self.detail = "Stopped"

    def jpeg(self) -> bytes | None:
        with self._frame_lock:
            return self._jpeg

    def state(self) -> dict:
        cameras = []
        for camera in load_cameras():
            cameras.append(
                {
                    "name": camera.name,
                    "host": public_host(camera.source),
                    "active": camera.name == self.active_name,
                    "crop": list(camera.crop if camera.name != self.active_name else self.settings.crop),
                }
            )
        active = next((camera for camera in cameras if camera["active"]), None)
        return {
            "status": self.status,
            "detail": self.detail,
            "camera": self.active_name,
            "crop": list(self.settings.crop if active else []),
            "cameras": cameras,
            "detector": self.settings.weights.name,
            "detectors": detector_choices(),
        }

    def select(self, name: str) -> None:
        known = {camera.name: camera for camera in load_cameras()}
        if name not in known:
            raise KeyError(name)
        with self._lock:
            if name == self.active_name:
                return
            self.active_name = name
            self._generation += 1
            self.settings.crop = known[name].crop
        self.status = "waiting"
        self.detail = "Switching"
        self._release_capture()

    def select_detector(self, name: str) -> None:
        path = save_detector(name)
        self.settings.weights = path
        pipeline = self._pipeline
        if pipeline is not None:
            pipeline.detector.use(path)
            pipeline.reset()

    def set_crop(self, values) -> tuple[float, float, float, float]:
        if not self.active_name:
            raise RuntimeError("No camera is selected")
        crop = save_camera_crop(self.active_name, values)
        self.settings.crop = crop
        return crop

    def _release_capture(self) -> None:
        with self._lock:
            capture = self._capture
        if capture is not None:
            capture.release()

    def _loop(self) -> None:
        self.status = "starting"
        self.detail = "Starting"
        try:
            self._pipeline = Pipeline(self.settings)
            self._database = Database(self.settings.database)
        except Exception:
            import traceback

            traceback.print_exc()
            self.status = "offline"
            self.detail = "The plate models could not be loaded."
            return
        cameras = load_cameras()
        if cameras and not self.active_name:
            self.active_name = cameras[0].name
            self.settings.crop = cameras[0].crop
        while not self._stop.is_set():
            camera = self._current_camera()
            if camera is None:
                self.status = "offline"
                self.detail = "No camera is configured."
                self._stop.wait(1)
                continue
            if not camera.source:
                self.status = "offline"
                self.detail = "This camera has no address configured."
                self._stop.wait(1)
                continue
            self.settings.crop = camera.crop
            self._pipeline.reset()
            self.shots.reset_tracks()
            with self._lock:
                generation = self._generation
            try:
                with open_capture(_coerce_source(camera.source)) as capture:
                    with self._lock:
                        self._capture = capture
                    self._read(capture, camera, generation)
            except RuntimeError:
                if self._stop.is_set():
                    break
                self.status = "offline"
                self.detail = "Could not open the camera."
                self._stop.wait(2)
            except cv2.error:
                if self._stop.is_set():
                    break
                self.status = "waiting"
                self.detail = "Waiting for a frame"
                self._stop.wait(1)
            finally:
                with self._lock:
                    self._capture = None

    def _current_camera(self) -> Camera | None:
        cameras = load_cameras()
        if not cameras:
            return None
        for camera in cameras:
            if camera.name == self.active_name:
                return camera
        self.active_name = cameras[0].name
        return cameras[0]

    def _read(self, capture, camera: Camera, generation: int) -> None:
        assert self._pipeline is not None
        assert self._database is not None
        live = isinstance(camera.source, str) and "://" in camera.source
        recorder = PassRecorder(
            self.settings.clip_dir,
            self.settings.snapshot_dir,
            pre_seconds=self.settings.clip_pre_seconds,
            post_seconds=self.settings.clip_post_seconds,
            source_fps=capture.get(cv2.CAP_PROP_FPS),
        )
        misses = 0
        self.status = "live"
        self.detail = "Live"
        try:
            while not self._stop.is_set():
                with self._lock:
                    if generation != self._generation:
                        break
                try:
                    ok, frame = capture.read()
                except cv2.error:
                    break
                if not ok or frame is None:
                    self.status = "waiting"
                    self.detail = "Waiting for a frame"
                    if not live or misses > 50:
                        break
                    misses += 1
                    continue
                misses = 0
                self.status = "live"
                self.detail = "Live"
                self._publish(frame, recorder, camera.name)
        finally:
            for saved in recorder.flush():
                self._store(saved, camera.name)

    def _publish(self, frame, recorder: PassRecorder, camera_name: str) -> None:
        assert self._pipeline is not None
        recorder.note_frame(frame)
        locked, reads, detections, _zone = self._pipeline.process(frame)
        active_ids = {detection.track_id for detection in detections if detection.track_id is not None}
        for track_id, text in reads:
            print(f"plate {text} (track {track_id})", flush=True)
        for vote in locked:
            print(
                f"confirmed track {vote.track_id}: {vote.plate} ({vote.count}/{vote.total})",
                flush=True,
            )
            recorder.start(vote, self._pipeline.plate_crops.get(vote.track_id))
        for saved in recorder.observe(active_ids):
            self._store(saved, camera_name)
        shown = draw_tracks(frame, detections, self._pipeline.labels, None)
        shot = self.shots.capture(shown, detections, self._pipeline.labels, camera_name)
        if shot is not None:
            print(f"shot {shot.plate} -> {shot.name}", flush=True)
        height, width = shown.shape[:2]
        if width > 1280:
            scale = 1280 / width
            shown = cv2.resize(shown, (1280, max(1, int(height * scale))))
        ok, encoded = cv2.imencode(".jpg", shown, [int(cv2.IMWRITE_JPEG_QUALITY), 80])
        if not ok:
            return
        with self._frame_lock:
            self._jpeg = encoded.tobytes()

    def _store(self, saved, camera_name: str) -> None:
        assert self._database is not None
        self._database.insert(
            plate=saved.plate,
            track_id=saved.track_id,
            vote_count=saved.vote_count,
            vote_total=saved.vote_total,
            clip_path=saved.clip_path,
            snapshot_path=saved.snapshot_path,
            seen_at=saved.seen_at,
            camera=camera_name,
        )
        print(f"saved {saved.plate} -> {saved.clip_path}", flush=True)
