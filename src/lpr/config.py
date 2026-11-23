"""Load YAML config and resolve paths from the repository root."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

import yaml

ROOT = Path(__file__).resolve().parents[2]


def _load_yaml(path: Path) -> dict:
    with path.open(encoding="utf-8") as handle:
        data = yaml.safe_load(handle) or {}
    if not isinstance(data, dict):
        raise ValueError(f"{path} must contain a mapping")
    return data


def _load_dotenv(path: Path) -> None:
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        text = line.strip()
        if not text or text.startswith("#") or "=" not in text:
            continue
        key, value = text.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip())


def _resolve_source(raw: str) -> str:
    source = raw.strip()
    if source.startswith("env:"):
        source = os.environ.get(source.removeprefix("env:"), "").strip()
    if not source or source.isdigit() or "://" in source:
        return source
    return str(_resolve(source))


def _resolve(value: str | Path) -> Path:
    path = Path(value)
    if path.is_absolute():
        return path
    return (ROOT / path).resolve()


def normalize_crop(values) -> tuple[float, float, float, float]:
    """Clamp a lane box to fractions of the frame."""
    numbers = [float(value) for value in values]
    if len(numbers) != 4:
        raise ValueError("Crop needs left, top, right, and bottom")
    left, right = sorted((numbers[0], numbers[2]))
    top, bottom = sorted((numbers[1], numbers[3]))
    left, right = min(1.0, max(0.0, left)), min(1.0, max(0.0, right))
    top, bottom = min(1.0, max(0.0, top)), min(1.0, max(0.0, bottom))
    if right - left < 0.02:
        right = min(1.0, left + 0.02)
        left = max(0.0, right - 0.02)
    if bottom - top < 0.02:
        bottom = min(1.0, top + 0.02)
        top = max(0.0, bottom - 0.02)
    return (round(left, 4), round(top, 4), round(right, 4), round(bottom, 4))


DETECTOR_LABELS = {
    "plate_detector.pt": "YOLO11n",
    "plate_yolo11s.pt": "YOLO11s",
}


def detector_choices() -> list[dict]:
    """Fine-tuned plate weights in models/. Base COCO weights are not listed."""
    choices = []
    for path in sorted((ROOT / "models").glob("plate*.pt")):
        choices.append({"name": path.name, "label": DETECTOR_LABELS.get(path.name, path.stem)})
    return choices


def detector_path(name: str) -> Path:
    if not name or Path(name).name != name or not name.endswith(".pt") or not name.startswith("plate"):
        raise KeyError(name)
    path = (ROOT / "models" / name).resolve()
    if path.parent != (ROOT / "models").resolve() or not path.is_file():
        raise KeyError(name)
    return path


def save_detector(name: str) -> Path:
    """Remember the chosen plate detector in configs/default.yaml."""
    path = detector_path(name)
    config = ROOT / "configs" / "default.yaml"
    lines = config.read_text(encoding="utf-8").splitlines()
    replaced = False
    updated = []
    for line in lines:
        if line.startswith("weights:"):
            updated.append(f"weights: models/{path.name}")
            replaced = True
        else:
            updated.append(line)
    if not replaced:
        updated.append(f"weights: models/{path.name}")
    config.write_text("\n".join(updated) + "\n", encoding="utf-8")
    return path


def public_host(source: str) -> str:
    """Host or file name safe to show. Credentials stay out of the page."""
    if not source or "://" not in source:
        return Path(source).name if source else ""
    parts = urlsplit(source)
    host = parts.hostname or ""
    if parts.port:
        host = f"{host}:{parts.port}"
    return host


@dataclass(frozen=True)
class Camera:
    name: str
    source_ref: str
    source: str
    crop: tuple[float, float, float, float]


def load_cameras(path: Path | None = None) -> list[Camera]:
    _load_dotenv(ROOT / ".env")
    default = _load_yaml(ROOT / "configs" / "default.yaml")
    fallback = tuple(float(value) for value in default.get("crop", (0.30, 0.50, 0.63, 0.70)))
    camera_path = path or (ROOT / "configs" / "cameras.yaml")
    cameras = []
    for item in _load_yaml(camera_path).get("cameras") or []:
        if not isinstance(item, dict):
            continue
        source_ref = str(item.get("source") or "")
        cameras.append(
            Camera(
                name=str(item.get("name") or "Camera"),
                source_ref=source_ref,
                source=_resolve_source(source_ref),
                crop=normalize_crop(item.get("crop", fallback)),
            )
        )
    return cameras


def save_camera_crop(name: str, crop, path: Path | None = None) -> tuple[float, float, float, float]:
    """Store one camera's lane box. The values are fractions of the frame."""
    normalized = normalize_crop(crop)
    camera_path = path or (ROOT / "configs" / "cameras.yaml")
    data = _load_yaml(camera_path)
    found = False
    for item in data.get("cameras") or []:
        if str(item.get("name")) == name:
            item["crop"] = list(normalized)
            found = True
            break
    if not found:
        raise KeyError(name)
    camera_path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    return normalized


@dataclass
class Settings:
    device: int | str = 0
    imgsz: int = 640
    conf: float = 0.25
    iou: float = 0.7
    tracker: str = "bytetrack.yaml"
    weights: Path = field(default_factory=lambda: ROOT / "models" / "plate_detector.pt")
    ocr_every_n: int = 5
    min_votes: int = 3
    ocr_model: str = "cct-s-v2-global-model"
    allowed_chars: str = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"
    plate_regex: str = r"^[A-Z0-9]{4,8}$"
    source: str = ""
    crop: tuple[float, float, float, float] = (0.30, 0.50, 0.63, 0.70)
    database: Path = field(default_factory=lambda: ROOT / "logs" / "lpr.sqlite")
    snapshot_dir: Path = field(default_factory=lambda: ROOT / "logs" / "snapshots")
    detection_dir: Path = field(default_factory=lambda: ROOT / "logs" / "detections")
    clip_dir: Path = field(default_factory=lambda: ROOT / "logs" / "clips")
    clip_pre_seconds: float = 3.0
    clip_post_seconds: float = 1.0


def load_settings() -> Settings:
    _load_dotenv(ROOT / ".env")
    folder = ROOT / "configs"
    default = _load_yaml(folder / "default.yaml")
    ocr = _load_yaml(folder / "ocr.yaml")
    cameras = load_cameras(folder / "cameras.yaml")
    source = os.environ.get("LPR_SOURCE", "").strip()
    if not source and cameras:
        source = cameras[0].source
    elif source and not source.isdigit() and "://" not in source:
        source = str(_resolve(source))
    fallback_crop = tuple(float(value) for value in default.get("crop", (0.30, 0.50, 0.63, 0.70)))
    device = default.get("device", 0)
    if isinstance(device, str) and device.isdigit():
        device = int(device)
    return Settings(
        device=device,
        imgsz=int(default.get("imgsz", 640)),
        conf=float(default.get("conf", 0.25)),
        iou=float(default.get("iou", 0.7)),
        tracker=str(default.get("tracker", "bytetrack.yaml")),
        weights=_resolve(default.get("weights", "models/plate_detector.pt")),
        ocr_every_n=int(default.get("ocr_every_n", 5)),
        min_votes=int(default.get("min_votes", 3)),
        ocr_model=str(ocr.get("model", "cct-s-v2-global-model")),
        allowed_chars=str(ocr.get("allowed_chars", "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789")),
        plate_regex=str(ocr.get("regex", r"^[A-Z0-9]{4,8}$")),
        source=source,
        crop=cameras[0].crop if cameras else normalize_crop(fallback_crop),
        database=_resolve(default.get("database", "logs/lpr.sqlite")),
        snapshot_dir=_resolve(default.get("snapshot_dir", "logs/snapshots")),
        detection_dir=_resolve(default.get("detection_dir", "logs/detections")),
        clip_dir=_resolve(default.get("clip_dir", "logs/clips")),
        clip_pre_seconds=float(default.get("clip_pre_seconds", 3.0)),
        clip_post_seconds=float(default.get("clip_post_seconds", 1.0)),
    )
