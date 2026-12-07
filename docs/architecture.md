# Architecture

```text
camera (RTSP) → lane crop → detect → track → OCR every Nth sighting → vote → record pass → SQLite + snapshot + clip
                                         └→ shot (first sighting of each track) → logs/detections
web page ← MJPEG stream + JSON API ← LiveSession (background thread)
```

## Components

| Module | Role |
| --- | --- |
| `capture/stream.py` | Opens a file, RTSP stream, or webcam with OpenCV and yields frames; RTSP uses TCP |
| `detection/postprocess.py` | Cuts the lane crop out of the frame before detection and shifts boxes back to full-frame coordinates |
| `detection/detector.py` | Fine-tuned YOLO plate detector (YOLO11s default, YOLO11n selectable); can swap weights at run time |
| `tracking/tracker.py` | ByteTrack through Ultralytics, so each plate keeps one track ID as the car moves |
| `recognition/ocr.py` | fast-plate-ocr (`cct-s-v2-global-model`) reads the plate crop |
| `recognition/validate.py` | Cleans each read to `A–Z0–9` and accepts a plate once the same text wins `min_votes` times and matches `^[A-Z0-9]{4,8}$` |
| `pipeline.py` | Runs crop → detect → track → read → vote for one frame |
| `storage/snapshots.py` | `PassRecorder` keeps a short frame buffer and writes a snapshot and an MP4 clip (3 s before, 1 s after) when a confirmed plate leaves |
| `storage/shots.py` | Saves the annotated frame the first time each track appears, with a JSON sidecar (plate or `unread`, camera, time); keeps the newest 200 |
| `storage/database.py` | SQLite `passes` table, WAL mode |
| `api/session.py` | Background thread that reads the active camera, runs the pipeline, publishes the latest JPEG, and stores passes |
| `api/app.py` | FastAPI app serving the page and the API below |
| `api/static/` | The page: live feed, camera and detector menus, Draw crop, Shots, Passes, and the clip player |
| `config.py` | Loads `.env` and the YAML configs, resolves paths, and saves crop and detector choices |

## Web API

All routes are served by `scripts/serve.py` on `127.0.0.1:8000` only.

| Method | Route | Purpose |
| --- | --- | --- |
| GET | `/` | The page |
| GET | `/api/status` | Status, active camera, crop, cameras, detectors |
| POST | `/api/cameras/active` | Switch camera by name |
| POST | `/api/detector` | Switch detector by weights file name |
| PUT | `/api/crop` | Save the active camera's lane crop |
| GET | `/api/stream` | Live MJPEG feed (frames scaled to 1280 px wide) |
| GET | `/api/shots`, `/api/shots/{name}` | Recent shots and their images |
| GET | `/api/passes?plate=` | Recent confirmed passes, filtered by plate text |
| GET | `/api/passes/{id}/snapshot`, `/api/passes/{id}/clip` | A pass's snapshot and clip (clip transcoded to H.264 when `ffmpeg` is available) |

## Storage

`logs/lpr.sqlite`, table `passes`: `id`, `plate`, `track_id`, `vote_count`, `vote_total`, `seen_at`, `clip_path`, `snapshot_path`, `camera`. Older databases gain the `camera` column on open.

Media goes to `logs/snapshots`, `logs/clips`, and `logs/detections`. All of `logs/` is gitignored.

## Security as built

- Camera addresses and credentials live in `.env`, which is gitignored. The page and console show only the host.
- The server binds to `127.0.0.1`, so it is reachable only from the machine running it.
- File routes only serve files inside their configured folders, and shot names are checked against path traversal.
- Detector selection only accepts `models/plate*.pt` files.

Not built: authentication, encryption of stored media, and a retention rule beyond the 200-shot limit. These are part of the proposal's data-security goal (see [findings.md](findings.md)).
