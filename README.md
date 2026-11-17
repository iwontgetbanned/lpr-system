# lpr-system

ISIN 499 capstone project. The prototype uses fine-tuned YOLO11s for license plate detection, ByteTrack for tracking, and fast-plate-ocr for character recognition. Repeated reads are voted on before a confirmed pass is recorded in SQLite with a snapshot and short clip.

## Run on recorded footage

From the repository root:

```powershell
python -m pip install -r requirements.txt
python scripts/run.py --source "data/samples/your-video.mp4"
```

Place the team's trained weights at `models/plate_yolo11s.pt` or update `weights` in `configs/default.yaml`. The trained weights and sample footage are local assets. The older YOLO11n training results are documented in [docs/results.md](docs/results.md). Camera input can be configured locally through `LPR_SOURCE` in `.env`. Live camera OCR is still inconsistent.

Set `crop` in `configs/default.yaml` to normalized `[left, top, right, bottom]` coordinates. Use `[0.0, 0.0, 1.0, 1.0]` for the whole frame or `[0.30, 0.50, 0.63, 0.70]` as the previous near-lane setting. Adjust the coordinates to match the view in your source video.

Confirmed passes go to `logs/lpr.sqlite`, `logs/snapshots`, and `logs/clips` by default. Clips use the frame rate reported by OpenCV, with a 15 FPS fallback for invalid or unavailable metadata. Prerecorded footage uses frame timestamps derived from its reported rate so inference speed does not determine the pre/post recording windows.

## Verify event storage offline

```powershell
python -m pip install opencv-python numpy pyyaml
python scripts/demo_saved_event.py
python -m unittest discover -s tests -v
```

The demo creates a synthetic 25 FPS video and injects three matching plate reads. It checks the confirmed plate's SQLite row, decodes the saved snapshot, and reads back the video to verify its frame rate and frame count. Each run writes its own directory under `logs/`. The demo measures storage and playback behavior. Measuring recognition accuracy requires labeled real plate footage.
