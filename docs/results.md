# Results

The plate detector works on held-out images and on the live feed. Plate reading works on close-up phone video but not on the street camera.

## Pretrained model comparison (midsemester)

Five pretrained YOLO models ran on the same 7,301 frames of our street footage on the RTX 5070, warmup frames excluded. Car counts are per-frame detections added up, not unique cars. Runs are in `runs/detect/cmp_*`.

| Model | FPS | Car detections |
| --- | --- | --- |
| YOLOv8n | 224 | 16,063 |
| YOLO11s | 167 | 24,431 |
| YOLO11n | 163 | 18,268 |
| YOLO26n | 163 | 14,298 |
| YOLO11m | 130 | 28,116 |

YOLO11s matched YOLO11n's speed and found 34% more cars, so the live page offers YOLO11s and YOLO11n.

## Fine-tuned plate detectors

Both were trained on the plate dataset ([dataset.md](dataset.md)) at 640 px, batch 16, up to 50 epochs with early-stop patience 10, and validated on the 87 held-out test images.

| Detector | File | Run | Best mAP50 | Precision | Recall | Best mAP50-95 |
| --- | --- | --- | --- | --- | --- | --- |
| YOLO11s (default) | `models/plate_yolo11s.pt` | `runs/detect/plate_yolo11s` | 0.966 (epoch 44) | 0.962 | 0.873 | 0.559 (epoch 42) |
| YOLO11n | `models/plate_detector.pt` | `runs/detect/plate_yolo11n-3` | 0.944 (epoch 41) | 0.962 | 0.839 | 0.519 (epoch 33) |

Precision and recall are from the best-mAP50 epoch in each run's `results.csv`. The final presentation quotes the YOLO11n detector at 0.92 mAP50, 0.95 precision, 0.87 recall, and 0.52 mAP50-95 on the 87 test images.

## Offline pipeline (midsemester)

On test clip `IMG_1381.MOV` (phone video, close to the plates), detect → track → read every fifth sighting → vote (3+ wins) returned one plate per track:

| Plate | Winning reads |
| --- | --- |
| 5PNA08 | 11 of 13 |
| ESZ107 | 26 of 26 |
| EKY1893 | 15 of 23 |

## Live camera (final)

- Plate boxes are drawn on the live feed, and shots, passes, and clips are saved.
- Every shot is labeled `unread`: OCR cannot read the plates. A plate at 12:14 in the intersection was 36 px wide; the reader needs about 120 px. See [findings.md](findings.md).
- OCR accuracy on labeled footage was never measured, so the proposal's 80% full-plate target is untested.
