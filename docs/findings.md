# Findings and next steps

Final status, December 2026. Detection works; reading plates from the current camera position does not, because each plate covers too few pixels.

## Proposal goals

| Goal | Status |
| --- | --- |
| 1. Detect vehicles in live video with a trained YOLO model | Done: fine-tuned plate detector runs on the live feed |
| 2. Locate and read each plate, and measure accuracy | Partly: plates are located; live reads come back `unread`, and accuracy was not measured |
| 3. Test across lighting, angles, plate types, and speeds | Not done: blocked by the reading problem |
| 4. Secure the data (storage, access controls, retention) | Partly: credentials kept out of the repo, local-only server; no authentication, encryption, or retention rule |
| 5. Show a use case (gate access, parking, watchlist) | Not done: watchlist alerts need a dependable read |
| 6. Document architecture, data flow, and security | Done: [architecture.md](architecture.md) |

## Midsemester next steps, checked

| Step | Status |
| --- | --- |
| Show plate boxes live | Done |
| Save each read | Partly: shots and pass clips are saved, but reads are `unread` |
| Alert on a watchlist | Not built: needs a read to match against |

## Why live plates can't be read

The crop the detector passes to OCR is a blur of gray pixels. A pickup's plate in the intersection was 36 px wide; the reader needs about 120 px. No setting fixes it:

- The camera already records at 4K (3840 × 2160); there is no higher resolution.
- The lens is fixed, so it cannot zoom in on a far car.
- A plate only gets more pixels as the car comes closer.
- Upscaling the crop in software stretches the same smear without adding detail.
- From this mounting spot, cars driving away down the middle of the street will keep failing.

The page's Draw crop tool limits detection to the near lane, where cars pass closest and the plate faces the lens. A quick test: if a person can read the characters inside the green box, OCR has a chance.

## Lessons

1. **Detection was the easy part.** The detector reached 0.92+ mAP50 and finds plates on the live feed.
2. **Pixels on the plate decide the read.** A 36 px plate cannot be read, whatever the model.
3. **Camera placement comes first.** Test mounting and distance with the real camera before building on top of it.
4. **Close-up tests can mislead.** Phone video near the car read plates well; the street camera did not.

## If we were to continue

**Option A: fix the read.** Move the camera closer to the cars, for example aimed at the driveway, so plates are about 120 px wide. Challenge: the house is a rental, with nowhere to mount the camera.

**Option B: change the goal.** Pivot to vehicle classification. YOLO already finds cars and trucks well from this view, and the live page, camera, and saved shots all carry over.

Either way, the remaining proposal work follows:

- watchlist alerts (`src/lpr/alerts/notifier.py` and `WEBHOOK_URL` are placeholders)
- authentication, encrypted storage, and a retention rule for saved media
- a labeled accuracy test against the 80% full-plate target, and restoring `ocr_every_n: 5` and `min_votes: 3` in `configs/default.yaml`
