"""Save a short clip and a plate still for each confirmed pass."""

from __future__ import annotations

import math
import time
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import cv2
import numpy as np

from lpr.recognition.validate import PlateVote


@dataclass
class SavedPass:
    plate: str
    track_id: int
    vote_count: int
    vote_total: int
    seen_at: str
    clip_path: str
    snapshot_path: str


@dataclass
class _OpenPass:
    vote: PlateVote
    seen_at: str
    frames: list = field(default_factory=list)
    snapshot: np.ndarray | None = None
    last_seen: float = 0.0


class PassRecorder:
    """Keep the last few seconds of video, then save them when a plate leaves the lane."""

    def __init__(
        self,
        clip_dir: Path,
        snapshot_dir: Path,
        pre_seconds: float = 3.0,
        post_seconds: float = 1.0,
        max_width: int = 1280,
        max_clip_seconds: float = 20.0,
        clock=None,
        source_fps: float = 15.0,
    ) -> None:
        self.clip_dir = Path(clip_dir)
        self.snapshot_dir = Path(snapshot_dir)
        self.clip_dir.mkdir(parents=True, exist_ok=True)
        self.snapshot_dir.mkdir(parents=True, exist_ok=True)
        self.pre_seconds = pre_seconds
        self.post_seconds = post_seconds
        self.max_width = max_width
        self.max_clip_seconds = max_clip_seconds
        self.fps = source_fps if math.isfinite(source_fps) and source_fps > 0 else 15.0
        self._clock = clock or time.monotonic
        self._buffer: deque[tuple[float, np.ndarray]] = deque()
        self._open: dict[int, _OpenPass] = {}
        self._now = 0.0
        self._current: np.ndarray | None = None

    def note_frame(self, frame, *, timestamp: float | None = None) -> None:
        self._now = self._clock() if timestamp is None else timestamp
        self._current = _fit_width(frame, self.max_width)
        self._buffer.append((self._now, self._current))
        cutoff = self._now - self.pre_seconds
        while self._buffer and self._buffer[0][0] < cutoff:
            self._buffer.popleft()

    def start(self, vote: PlateVote, plate_crop) -> None:
        if vote.track_id in self._open or self._current is None:
            return
        snapshot = plate_crop if plate_crop is not None and getattr(plate_crop, "size", 0) else self._current
        self._open[vote.track_id] = _OpenPass(
            vote=vote,
            seen_at=datetime.now().strftime("%Y%m%d_%H%M%S"),
            frames=[image for _, image in self._buffer],
            snapshot=snapshot.copy(),
            last_seen=self._now,
        )

    def observe(self, active_ids: set[int]) -> list[SavedPass]:
        """Add this frame to open passes and close any track that has left."""
        finished: list[SavedPass] = []
        for track_id, passage in list(self._open.items()):
            if passage.frames and passage.frames[-1] is self._current:
                if track_id in active_ids:
                    passage.last_seen = self._now
            else:
                self._append(passage)
                if track_id in active_ids:
                    passage.last_seen = self._now
            if self._now - passage.last_seen < self.post_seconds:
                continue
            finished.append(self._close(passage))
            del self._open[track_id]
        return finished

    def flush(self) -> list[SavedPass]:
        finished = [self._close(passage) for passage in self._open.values()]
        self._open.clear()
        return finished

    def _append(self, passage: _OpenPass) -> None:
        if self._current is None:
            return
        if len(passage.frames) >= max(int(self.max_clip_seconds * self.fps), 1):
            return
        passage.frames.append(self._current)

    def _close(self, passage: _OpenPass) -> SavedPass:
        stamp = passage.seen_at
        plate = "".join(ch for ch in passage.vote.plate if ch.isalnum()) or "plate"
        clip_path = self.clip_dir / f"{stamp}_{plate}.mp4"
        snapshot_path = self.snapshot_dir / f"{stamp}_{plate}.jpg"
        if passage.snapshot is not None:
            cv2.imwrite(str(snapshot_path), passage.snapshot)
        _write_clip(passage.frames, clip_path, self.fps)
        return SavedPass(
            plate=passage.vote.plate,
            track_id=passage.vote.track_id,
            vote_count=passage.vote.count,
            vote_total=passage.vote.total,
            seen_at=stamp,
            clip_path=str(clip_path),
            snapshot_path=str(snapshot_path),
        )


def _fit_width(frame, max_width: int):
    height, width = frame.shape[:2]
    if width <= max_width:
        return frame.copy()
    scale = max_width / width
    return cv2.resize(frame, (max_width, max(1, int(height * scale))))


def _write_clip(frames: list, path: Path, fps: float = 15.0) -> None:
    if not frames:
        return
    height, width = frames[0].shape[:2]
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), fps, (width, height))
    if not writer.isOpened():
        return
    for frame in frames:
        if frame.shape[0] != height or frame.shape[1] != width:
            frame = cv2.resize(frame, (width, height))
        writer.write(frame)
    writer.release()
