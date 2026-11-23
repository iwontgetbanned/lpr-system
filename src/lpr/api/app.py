"""Local page for the live lane, cameras, and saved passes."""

from __future__ import annotations

import subprocess
import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from lpr.config import ROOT, load_settings
from lpr.storage.database import Database

from .session import LiveSession

STATIC = Path(__file__).resolve().parent / "static"
settings = load_settings()
session = LiveSession(settings)


class CameraChoice(BaseModel):
    name: str


class DetectorChoice(BaseModel):
    name: str


class CropUpdate(BaseModel):
    crop: list[float] = Field(min_length=4, max_length=4)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    session.start()
    yield
    session.stop()


app = FastAPI(lifespan=lifespan)
app.mount("/static", StaticFiles(directory=STATIC), name="static")


@app.get("/")
def index():
    return FileResponse(STATIC / "index.html")


@app.get("/api/status")
def status():
    return session.state()


@app.post("/api/cameras/active")
def activate_camera(choice: CameraChoice):
    try:
        session.select(choice.name)
    except KeyError:
        raise HTTPException(status_code=404, detail="That camera is not configured.") from None
    return session.state()


@app.post("/api/detector")
def activate_detector(choice: DetectorChoice):
    try:
        session.select_detector(choice.name)
    except KeyError:
        raise HTTPException(status_code=404, detail="That detector is not available.") from None
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="That detector is not available.") from exc
    return session.state()


@app.put("/api/crop")
def update_crop(update: CropUpdate):
    try:
        crop = session.set_crop(update.crop)
    except KeyError:
        raise HTTPException(status_code=404, detail="That camera is not configured.") from None
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from None
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    return {"crop": list(crop)}


@app.get("/api/shots")
def shots():
    return session.shots.recent()


@app.get("/api/shots/{name}")
def shot_file(name: str):
    file = session.shots.file(name)
    if file is None:
        raise HTTPException(status_code=404, detail="That shot has no file.")
    return FileResponse(file, media_type="image/jpeg")


@app.get("/api/passes")
def passes(plate: str = ""):
    database = Database(settings.database)
    try:
        rows = database.recent(limit=100, plate=plate)
    finally:
        database.close()
    return [
        {
            "id": row["id"],
            "plate": row["plate"],
            "seen_at": row["seen_at"],
            "camera": row.get("camera") or "",
            "vote_count": row["vote_count"],
            "vote_total": row["vote_total"],
        }
        for row in rows
    ]


@app.get("/api/passes/{row_id}/snapshot")
def pass_snapshot(row_id: int):
    return _media(row_id, "snapshot_path", settings.snapshot_dir, "image/jpeg")


@app.get("/api/passes/{row_id}/clip")
def pass_clip(row_id: int):
    file = _stored_file(row_id, "clip_path", settings.clip_dir)
    return FileResponse(_playable_clip(file), media_type="video/mp4")


@app.get("/api/stream")
def stream():
    return StreamingResponse(_frames(), media_type="multipart/x-mixed-replace; boundary=frame")


def _frames():
    while True:
        frame = session.jpeg()
        if frame:
            yield b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" + frame + b"\r\n"
        time.sleep(0.05)


def _stored_file(row_id: int, column: str, root: Path) -> Path:
    database = Database(settings.database)
    try:
        row = database.get(row_id)
    finally:
        database.close()
    if row is None or not row.get(column):
        raise HTTPException(status_code=404, detail="That pass has no file.")
    file = Path(row[column]).resolve()
    try:
        file.relative_to(root.resolve())
    except ValueError:
        raise HTTPException(status_code=404, detail="That pass has no file.") from None
    if not file.is_file():
        raise HTTPException(status_code=404, detail="That pass has no file.")
    return file


def _media(row_id: int, column: str, root: Path, media_type: str) -> FileResponse:
    return FileResponse(_stored_file(row_id, column, root), media_type=media_type)


def _playable_clip(path: Path) -> Path:
    """Browsers play H.264. The recorder writes MPEG-4, so transcode when ffmpeg is present."""
    playable = path.with_name(f"{path.stem}.h264.mp4")
    if playable.is_file() and playable.stat().st_mtime >= path.stat().st_mtime:
        return playable
    try:
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-i",
                str(path),
                "-an",
                "-c:v",
                "libx264",
                "-pix_fmt",
                "yuv420p",
                "-movflags",
                "+faststart",
                str(playable),
            ],
            check=True,
            capture_output=True,
        )
    except (OSError, subprocess.CalledProcessError):
        return path
    return playable
