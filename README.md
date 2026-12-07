# lpr-system

ISIN 499 capstone project by Caden Raleigh and Ferris Farmer: a real-time license plate recognition system on a live 4K PoE security camera.

The system finds plates with a fine-tuned YOLO detector (YOLO11s by default, YOLO11n selectable), keeps one identity per plate with ByteTrack, and reads the plate with fast-plate-ocr. Repeated reads are voted on, and each confirmed pass is saved to SQLite with a snapshot and a short clip. A local web page shows the live feed, lets you switch cameras and detectors, draw the lane crop, and review saved shots and passes.

**Where it stands (December 2026):** detection works on the live feed, and shots, passes, and clips are saved. Reading plates from the street camera does not work: plates arrive at about 36 px wide, and the reader needs about 120 px. See [docs/findings.md](docs/findings.md) for the diagnosis and the two ways forward.

## Documentation

| Document | What it covers |
| --- | --- |
| [docs/architecture.md](docs/architecture.md) | Components, data flow, web API, storage, and security notes |
| [docs/results.md](docs/results.md) | Model comparison, detector training results, and live results |
| [docs/findings.md](docs/findings.md) | Why live plates can't be read, lessons, and if we were to continue |
| [docs/dataset.md](docs/dataset.md) | Plate dataset layout and label format |
| [docs/status_report_current.md](docs/status_report_current.md) | Status report 8 (November 16, 2026) |

## Hardware

- Smart 4K PoE security camera (3840 × 2160, fixed lens, about 100 ft night vision)
- Omada POE160S PoE+ injector (up to 30 W, Gigabit)
- Cable Matters Cat 6 cable, 25 ft
- NVIDIA RTX 5070 for training and inference

## Setup

From the repository root, in a Python 3.10+ virtual environment:

```powershell
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Fill in `.env`:

- `LPR_SOURCE`: the primary camera (RTSP URL, video file path, or webcam index). The camera uses a dynamic IP, so update this when its address changes.
- `LPR_SOURCE_2`: optional second camera, shown in the page's camera menu.
- `LPR_DEVICE`: CUDA device index, or `cpu`.

`.env` is gitignored, so camera credentials stay out of the repository. The page shows only the camera's host, never its credentials.

Trained weights are local assets and are not committed. Place them in `models/`:

- `models/plate_yolo11s.pt`: fine-tuned YOLO11s (default)
- `models/plate_detector.pt`: fine-tuned YOLO11n

Any `models/plate*.pt` file appears in the page's detector menu.

## Run the live web page

```powershell
python scripts/serve.py
```

Open http://127.0.0.1:8000. The page:

- streams the live feed with a green box around each detected plate
- switches cameras (from `configs/cameras.yaml`) and detectors (from `models/plate*.pt`); the detector choice is saved to `configs/default.yaml`
- **Draw crop** sets the lane zone for the active camera; detection runs only inside it, and it is saved to `configs/cameras.yaml`
- **Shots** lists a screenshot the first time each plate track appears, labeled with the read or `unread`; the newest 200 are kept in `logs/detections`
- **Passes** lists confirmed plates with a snapshot and playable clip, searchable by plate text

Clips are transcoded to H.264 for the browser when `ffmpeg` is on the PATH; otherwise the original MPEG-4 file is served.

## Run on recorded footage or a camera without the page

```powershell
python scripts/run.py --source "data/samples/your-video.mp4"
```

`--source` takes a file path, stream URL, or webcam index; without it the first camera in `configs/cameras.yaml` is used. An OpenCV window shows the tracked plates; press `q` to stop. Reads, confirmed plates, shots, and saved passes are printed to the console.

Prerecorded footage uses frame timestamps from its reported frame rate, so inference speed does not change the clip windows. Clips use the source FPS, with a 15 FPS fallback when the source reports none.

## Configuration

| File | Settings |
| --- | --- |
| `configs/default.yaml` | Detector weights, device, image size, confidence, IoU, tracker, OCR frequency (`ocr_every_n`), votes needed (`min_votes`), storage paths, clip pre/post seconds |
| `configs/cameras.yaml` | One entry per camera: name, `source` (`env:LPR_SOURCE` reads from `.env`), and `crop` |
| `configs/ocr.yaml` | fast-plate-ocr model, allowed characters, plate pattern (`^[A-Z0-9]{4,8}$`) |
| `configs/data.yaml` | Dataset paths for training |

`crop` is `[left, top, right, bottom]` as fractions of the frame. `[0.0, 0.0, 1.0, 1.0]` is the whole frame. Each camera's crop in `cameras.yaml` overrides the fallback in `default.yaml`. Put the zone where cars pass nearest the camera with the plate facing the lens.

`configs/default.yaml` currently has `ocr_every_n: 1` and `min_votes: 1`, a temporary test setting that saves the first valid read. The design values, used in the midsemester results, are `5` and `3`.

## Train the detector

```powershell
python scripts/train.py
```

Fine-tunes YOLO11s on `configs/data.yaml` for 50 epochs at 640 px, batch 16, early-stop patience 10. Output goes to `runs/detect/plate_yolo11s`. Copy `weights/best.pt` to `models/plate_yolo11s.pt` to use it.

## Tests and offline demo

```powershell
python -m unittest discover -s tests -v
python scripts/demo_saved_event.py
```

The suite has 16 tests covering detector selection, crop handling, hiding camera credentials, SQLite storage, saved passes, shots, clip frame rates, and plate voting.

The demo creates a synthetic 25 FPS video, injects three matching reads of `DEMO123`, and checks the SQLite row, the snapshot, and the clip's frame rate and frame count. It tests storage and playback, not recognition accuracy.

## Not built yet

These files are placeholders: `scripts/benchmark.py`, `scripts/evaluate.py`, `scripts/export.py`, `scripts/prepare_dataset.py`, `src/lpr/alerts/notifier.py` (watchlist alerts and `WEBHOOK_URL`), `src/lpr/capture/frame_buffer.py`, `src/lpr/recognition/preprocess.py`, `src/lpr/utils/logging.py`, `src/lpr/utils/timing.py`.
