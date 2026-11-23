"""Save one still the first time each green plate box appears."""

from __future__ import annotations

import json
import threading
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import cv2


@dataclass
class PlateShot:
    name: str
    plate: str
    camera: str
    track_id: int | None
    seen_at: str


class DetectionShots:
    """Write the annotated frame once per track, including boxes the reader could not read."""

    def __init__(self, directory: Path, keep: int = 200, untracked_interval: float = 1.0, clock=None) -> None:
        self.directory = Path(directory)
        self.directory.mkdir(parents=True, exist_ok=True)
        self.keep = keep
        self.untracked_interval = untracked_interval
        self._clock = clock or _monotonic
        self._seen: dict[int, float] = {}
        self._last_untracked = float("-inf")
        self._lock = threading.Lock()

    def reset_tracks(self) -> None:
        with self._lock:
            self._seen.clear()
            self._last_untracked = float("-inf")

    def capture(self, frame, detections, labels: dict | None = None, camera: str = "", now: float | None = None) -> PlateShot | None:
        if frame is None or not detections:
            return None
        moment = self._clock() if now is None else now
        labels = labels or {}
        with self._lock:
            active = {detection.track_id for detection in detections if detection.track_id is not None}
            self._forget_absent(active, moment)
            fresh = [track_id for track_id in active if track_id not in self._seen]
            for track_id in active:
                if track_id in self._seen:
                    self._seen[track_id] = moment
            untracked = any(detection.track_id is None for detection in detections)
            due_untracked = untracked and moment - self._last_untracked >= self.untracked_interval
            if due_untracked:
                self._last_untracked = moment
            if not fresh and not due_untracked:
                return None
            plate = _caption(fresh, labels, untracked=due_untracked and not fresh)
            seen_at = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            name = f"{seen_at}.jpg"
            path = self.directory / name
            if not cv2.imwrite(str(path), frame):
                return None
            record = PlateShot(name=name, plate=plate, camera=camera, track_id=fresh[0] if len(fresh) == 1 else None, seen_at=seen_at)
            path.with_suffix(".json").write_text(json.dumps(record.__dict__), encoding="utf-8")
            for track_id in fresh:
                self._seen[track_id] = moment
            self._prune()
            return record

    def recent(self, limit: int = 40) -> list[dict]:
        shots = []
        with self._lock:
            paths = sorted(self.directory.glob("*.jpg"), reverse=True)
        for path in paths[:limit]:
            meta_path = path.with_suffix(".json")
            meta = {}
            if meta_path.is_file():
                try:
                    meta = json.loads(meta_path.read_text(encoding="utf-8"))
                except json.JSONDecodeError:
                    meta = {}
            shots.append(
                {
                    "name": path.name,
                    "plate": meta.get("plate") or "unread",
                    "camera": meta.get("camera") or "",
                    "seen_at": meta.get("seen_at") or path.stem,
                }
            )
        return shots

    def file(self, name: str) -> Path | None:
        if not name or Path(name).name != name or not name.endswith(".jpg"):
            return None
        path = (self.directory / name).resolve()
        try:
            path.relative_to(self.directory.resolve())
        except ValueError:
            return None
        if not path.is_file():
            return None
        return path

    def _forget_absent(self, active: set[int], now: float) -> None:
        for track_id, seen_at in list(self._seen.items()):
            if track_id not in active and now - seen_at > 60:
                del self._seen[track_id]

    def _prune(self) -> None:
        paths = sorted(self.directory.glob("*.jpg"), reverse=True)
        for path in paths[self.keep :]:
            path.unlink(missing_ok=True)
            path.with_suffix(".json").unlink(missing_ok=True)


def _caption(track_ids: list[int], labels: dict, untracked: bool) -> str:
    texts = [labels.get(track_id) or "unread" for track_id in track_ids]
    if untracked:
        texts.append("unread")
    return ", ".join(texts) if texts else "unread"


def _monotonic() -> float:
    import time

    return time.monotonic()
