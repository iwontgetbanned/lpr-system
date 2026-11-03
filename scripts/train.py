"""Fine-tune YOLO11s on the plate dataset."""

from pathlib import Path

from ultralytics import YOLO

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    model = YOLO(ROOT / "models" / "yolo11s.pt")
    model.train(
        data=str(ROOT / "configs" / "data.yaml"),
        epochs=50,
        imgsz=640,
        batch=16,
        device=0,
        patience=10,
        project=str(ROOT / "runs" / "detect"),
        name="plate_yolo11s",
    )


if __name__ == "__main__":
    main()
