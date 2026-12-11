# Headshot updater

Turns "Website Pic" Google Form uploads into consistently cropped `src/assets/brothers/First_Last.jpg` files. No Google login needed.

1. In Google Drive, open the form's upload folder (named like `Upload pic of yourself here (File responses)`), then right-click → **Download**. You get a .zip.
2. With Claude: run `/update-pictures`. By hand:

```bash
python3 scripts/headshots/update_headshots.py import ~/Downloads/<the zip>   # unpack new photos, match names
python3 scripts/headshots/update_headshots.py process                       # crop + .headshots/preview.png
python3 scripts/headshots/update_headshots.py apply                         # write into src/assets/brothers
```

`import` with no path uses the newest `.zip` in `.headshots/`, then the newest `*File responses*.zip` in `~/Downloads`.
You can download the whole folder every time. Photos that were already applied are recognized by content and skipped.

You don't need the responses spreadsheet. Google names each upload `<original name> - <uploader's Google account name>`,
and that account name is matched to `members.json`.

## One-time setup

```bash
pip3 install -r scripts/headshots/requirements.txt
```

## How cropping works

- Face detection: OpenCV YuNet (`models/face_detection_yunet_2023mar.onnx`, from opencv_zoo, MIT).
- The crop is square, the face box fills 42% of the frame height, and the eye line sits 38% from the top. These are the medians of the existing site photos.
- Output: 600×600 JPEG, quality 86, about 50–90 KB, with EXIF removed so phone GPS data doesn't end up on the site.
- Photos that can't hit the target (face too close, at the edge, several faces, no face, low resolution) are flagged in the report and on the preview.

## Files

| File | Purpose |
|---|---|
| `name_overrides.json` | Uploader name → `First_Last`, for Google account names that don't match the site, e.g. `{"Chet M": "Chetanya_Makkar"}` |
| `processed.json` | SHA-1 hashes of photos already applied (committed, so the next run skips them) |
| `.headshots/` (repo root) | Scratch: downloads, crops, preview, report (gitignored) |
