"""Read frames from a video file, webcam, or RTSP camera."""

from __future__ import annotations

from contextlib import contextmanager

import cv2


@contextmanager
def open_capture(source):
    capture = cv2.VideoCapture(source)
    try:
        if not capture.isOpened():
            raise RuntimeError("Could not open video source")
        capture.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        for prop in (cv2.CAP_PROP_OPEN_TIMEOUT_MSEC, cv2.CAP_PROP_READ_TIMEOUT_MSEC):
            capture.set(prop, 5000)
        yield capture
    finally:
        capture.release()


def read_frames(capture, *, retry: bool = False):
    """Yield BGR frames from an open capture."""
    misses = 0
    while True:
        ok, frame = capture.read()
        if not ok or frame is None:
            if not retry or misses > 50:
                break
            misses += 1
            continue
        misses = 0
        yield frame


def iter_frames(source):
    """Yield BGR frames. A network stream is retried briefly on a miss."""
    with open_capture(source) as capture:
        yield from read_frames(capture, retry=isinstance(source, str) and "://" in source)
