---
name: update-pictures
description: Update KTP UMD website brother headshots from the Website Pic Google Form: import the downloaded uploads zip, match names, face-crop, review, commit. Use for /update-pictures or update headshots.
---

# Update brother headshots (ktpumd.github.io)

Everything runs through `scripts/headshots/update_headshots.py` in the repo at `~/Projects/ktpumd.github.io`. Run commands from the repo root.
If you're in a linked cloud session, the repo is under `$HOME/mnt/ktpumd.github.io` in device_bash (ask for folder access if it isn't connected).

Headshots are master JPEGs in `src/assets/brothers/First_Last.jpg`. Astro builds the small AVIF/WebP versions for the site, so never convert or resize them by hand.

## 0. Preflight (silently)
- `python3 -c "import cv2, PIL, pillow_heif"`; if missing: `pip3 install -r scripts/headshots/requirements.txt` (add `--break-system-packages` on Linux if needed).
- `git status`: if there are uncommitted changes under `src/assets/brothers/`, ask before continuing.

## 1. Find the download
The input is the form's upload folder, downloaded from Drive as a .zip (or unzipped).
- If the user gave a path, use it. Otherwise `import` with no argument looks for the newest `.zip` in `.headshots/`, then the newest `*File responses*.zip` in `~/Downloads`.
- In a linked cloud session `~/Downloads` isn't reachable. If nothing is in `.headshots/`, ask the user to drop the zip into `ktpumd.github.io/.headshots/` (or to connect their Downloads folder).
- If no download exists, tell them: in Google Drive, right-click the form's `(File responses)` upload folder, choose Download, then run /update-pictures again.

## 2. Import
`python3 scripts/headshots/update_headshots.py import [PATH]`
- `new_photos: 0` -> nothing new since the last run; say so and stop.
- `unmatched`: these are Google account names that aren't in `src/data/members.json`. If the right member is obvious (nickname, middle name, or a typo with exactly one plausible match), add `"<uploader name exactly>": "First_Last"` to `scripts/headshots/name_overrides.json`. Otherwise ask the user with AskUserQuestion, listing candidates. Someone not in members.json at all is likely a new member - say so and ask whether to add them (and their pledge class).
- `multiple_uploads`: the newest is used. Glance at the others in `.headshots/inbox/` (see pending.json) in case an older one is the better photo.

## 3. Crop + review
`python3 scripts/headshots/update_headshots.py process`
Then **look at `.headshots/preview.png`** (old vs new, masked as circles like the site). Check each new crop: face centred, eyes about a third down, head + shoulders visible, similar zoom to the neighbours, not rotated, actually a headshot of the person (not a meme, group photo, or blank).
- If a crop looks wrong, open its source in `.headshots/inbox/` and either leave it out (`--skip First_Last` at apply) or tell the user why (photo too tight, face at the edge, low resolution) so they can ask the brother for a better one. Report flags point at likely problems, but always check the image itself.

## 4. Apply
`python3 scripts/headshots/update_headshots.py apply [--skip First_Last ...]`
Copies crops into `src/assets/brothers/` and records the photos' hashes in `scripts/headshots/processed.json` so the next download skips them. Skipped people come up again next run.

## 5. Commit
Repo rules (README): one working branch per term named `<Term><Year>Changes` (e.g. `Winter2027Changes`); commits are `[TermYY] Message`; merge to `master` only through a pull request the Webmaster approves.
- Run `npm run check` first; fix any errors it reports.
- Commit on the current term's `...Changes` branch. If on `master` or an older branch, check `git branch -a` for the newest `*Changes` branch; if it's unclear which term it is, ask.
- `git add src/assets/brothers scripts/headshots/processed.json scripts/headshots/name_overrides.json`
- `git commit -m "[Winter27] Update headshots: <names>"`
- Ask before pushing or opening a PR.

## Finish
One line: who got updated, who was skipped and why, and the branch/commit. Send the preview image.

## Other jobs
- Re-crop photos already on the site: copy them from `src/assets/brothers/` into a folder, run `process --local-dir <folder>`, review, then `apply --local-dir-run`. Files must be named `First_Last.<ext>`.
