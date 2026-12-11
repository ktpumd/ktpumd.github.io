#!/usr/bin/env python3
"""
KTP UMD headshot updater.

Takes the Google Form's upload folder as downloaded from Drive (a .zip or an
unzipped folder), matches each photo to members.json, face-detects and crops it
to the site's house style, and writes src/assets/brothers/First_Last.jpg.

Google Forms names uploads "<original name> - <uploader's Google account name>.<ext>",
so the photo files alone say who they belong to. No Google login needed.

    python3 scripts/headshots/update_headshots.py import [ZIP_OR_FOLDER]  # unpack new photos, match names
    python3 scripts/headshots/update_headshots.py process                 # crop into .headshots/out + preview
    python3 scripts/headshots/update_headshots.py apply                   # copy into src/assets/brothers

import with no path uses the newest *.zip in .headshots/, then the newest
"*File responses*.zip" in ~/Downloads.

Other entry points:
    process --local-dir DIR   crop files already named First_Last.<ext> (re-cropping old photos)

Everything intermediate lives in .headshots/ (gitignored). See scripts/headshots/README.md.
"""
from __future__ import annotations

import argparse
import difflib
import hashlib
import json
import re
import shutil
import sys
import unicodedata
import zipfile
from datetime import datetime
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
WORK = REPO / ".headshots"
INBOX = WORK / "inbox"          # new photos, named <sha1>.<ext>
OUT = WORK / "out"              # cropped results, named First_Last.jpg
BROTHERS = REPO / "src" / "assets" / "brothers"
MEMBERS = REPO / "src" / "data" / "members.json"
OVERRIDES = HERE / "name_overrides.json"
PROCESSED = HERE / "processed.json"     # sha1s of photos already applied
MODEL = HERE / "models" / "face_detection_yunet_2023mar.onnx"
IMAGE_EXT = {".jpg", ".jpeg", ".png", ".heic", ".heif", ".webp"}

# House style, measured from the median of the existing well-cropped headshots.
TARGET_FACE_H = 0.42   # face box height / frame height
TARGET_EYE_Y = 0.38    # eye line, fraction from top
OUT_SIZE = 600         # px; cards render at 140px, so this covers 4x displays
JPEG_QUALITY = 86


# ---------------------------------------------------------------- helpers
def load_json(p: Path, default):
    return json.loads(p.read_text()) if p.exists() else default


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z ]", "", s.lower()).strip()


def all_members() -> dict[str, str]:
    """normalized 'first last' -> filename stem 'First_Last' for every person on the site."""
    data = json.loads(MEMBERS.read_text())
    people = []
    for key in ("execBoard", "chairs", "brothers"):
        people += data.get(key, [])
    alumni = data.get("alumni", {})
    for group in (alumni.values() if isinstance(alumni, dict) else [alumni]):
        people += group
    out = {}
    for p in people:
        if "firstName" in p and "lastName" in p:
            out[norm(f"{p['firstName']} {p['lastName']}")] = f"{p['firstName']}_{p['lastName']}"
    return out


def match_name(raw: str, members: dict[str, str], overrides: dict[str, str]):
    """Return (stem | None, how). Conservative: anything uncertain comes back None for a human to resolve."""
    if raw in overrides:
        return overrides[raw], "override"
    n = norm(raw)
    if n in members:
        return members[n], "exact"
    if not n:
        return None, "empty"
    toks = n.split()
    # every typed token is a prefix of the member's tokens, in order ("chet" -> "chetan x" fails if ambiguous)
    cands = [stem for key, stem in members.items()
             if len(toks) <= len(key.split()) and all(k.startswith(t) for t, k in zip(toks, key.split()))]
    if len(cands) == 1 and len(toks) >= 2:
        return cands[0], "prefix"
    close = difflib.get_close_matches(n, members.keys(), n=2, cutoff=0.85)
    if len(close) == 1:
        return members[close[0]], "fuzzy"
    hint = ", ".join(c.replace("_", " ") for c in cands[:4]) or ", ".join(members[c].replace("_", " ") for c in close)
    return None, f"unmatched{' (candidates: ' + hint + ')' if hint else ''}"


def uploader_name(filename: str) -> str:
    """'IMG_2659 - Chetanya Makkar.jpeg' -> 'Chetanya Makkar' (Drive may add ' (1)' to duplicates)."""
    stem = Path(filename).stem
    name = stem.rsplit(" - ", 1)[1] if " - " in stem else stem
    return re.sub(r"\s*\(\d+\)$", "", name).strip()


def find_download() -> Path:
    zips = sorted(WORK.glob("*.zip"), key=lambda p: p.stat().st_mtime)
    if not zips:
        dl = Path.home() / "Downloads"
        zips = sorted(dl.glob("*File responses*.zip"), key=lambda p: p.stat().st_mtime) if dl.exists() else []
    if not zips:
        sys.exit("No download found. In Drive, right-click the form's upload folder -> Download, "
                 "then put the .zip in .headshots/ (or pass its path).")
    return zips[-1]


def iter_photos(src: Path):
    """Yield (filename, bytes, mtime) for every image in a zip or folder, recursively."""
    if src.is_dir():
        for f in sorted(src.rglob("*")):
            if f.is_file() and f.suffix.lower() in IMAGE_EXT and not f.name.startswith("."):
                yield f.name, f.read_bytes(), f.stat().st_mtime
    else:
        with zipfile.ZipFile(src) as z:
            for info in z.infolist():
                name = Path(info.filename).name
                if not info.is_dir() and Path(name).suffix.lower() in IMAGE_EXT and not name.startswith("."):
                    yield name, z.read(info), datetime(*info.date_time).timestamp()


# ---------------------------------------------------------------- import
def cmd_import(args):
    src = Path(args.path).expanduser() if args.path else find_download()
    if not src.exists():
        sys.exit(f"{src} not found")
    shutil.rmtree(INBOX, ignore_errors=True)
    INBOX.mkdir(parents=True, exist_ok=True)  # stale files are harmless: pending.json lists this run's
    done = set(load_json(PROCESSED, []))
    members, overrides = all_members(), load_json(OVERRIDES, {})
    pending, seen, already = [], set(), 0
    for name, data, mtime in iter_photos(src):
        sha = hashlib.sha1(data).hexdigest()
        if sha in seen:
            continue
        seen.add(sha)
        if sha in done:
            already += 1
            continue
        (INBOX / f"{sha}{Path(name).suffix.lower()}").write_bytes(data)
        who = uploader_name(name)
        stem, how = match_name(who, members, overrides)
        pending.append({"id": sha, "original": name, "uploader": who, "member": stem, "match": how,
                        "mtime": mtime, "file": str((INBOX / f"{sha}{Path(name).suffix.lower()}").relative_to(REPO))})

    # someone uploaded more than once: newest wins, but flag it so the older one gets a look
    by_person: dict[str, list] = {}
    for p in pending:
        by_person.setdefault(p["member"] or f"?{p['uploader']}", []).append(p)
    for group in by_person.values():
        group.sort(key=lambda p: p["mtime"])
        for p in group:
            p["superseded"] = p is not group[-1]
        if len(group) > 1:
            group[-1]["note"] = f"{len(group)} uploads; using {group[-1]['original']}"

    (WORK / "pending.json").write_text(json.dumps(pending, indent=2))
    active = [p for p in pending if not p["superseded"]]
    print(json.dumps({"source": str(src), "new_photos": len(active), "already_done": already,
                      "unmatched": [f"{p['uploader']} ({p['original']})" for p in active if not p["member"]],
                      "multiple_uploads": [p["note"] for p in active if p.get("note")],
                      "pending_file": ".headshots/pending.json"}, indent=2))


# ---------------------------------------------------------------- crop
def open_image(path: Path):
    from PIL import Image, ImageOps
    try:
        import pillow_heif  # iPhone uploads are often HEIC
        pillow_heif.register_heif_opener()
    except ImportError:
        pass
    im = Image.open(path)
    im = ImageOps.exif_transpose(im)
    if im.mode in ("RGBA", "LA", "P"):
        bg = Image.new("RGB", im.size, "white")
        im = im.convert("RGBA")
        bg.paste(im, mask=im.split()[-1])
        im = bg
    return im.convert("RGB")


def detect_face(im):
    """Largest confident face on a downscaled copy -> (box xywh, eye_mid xy, n_faces) in full-res coords."""
    import cv2
    import numpy as np
    scale = min(1.0, 1600 / max(im.size))
    small = im.resize((round(im.width * scale), round(im.height * scale))) if scale < 1 else im
    arr = cv2.cvtColor(np.asarray(small), cv2.COLOR_RGB2BGR)
    det = cv2.FaceDetectorYN.create(str(MODEL), "", (arr.shape[1], arr.shape[0]), 0.6)
    _, faces = det.detect(arr)
    if faces is None or len(faces) == 0:
        return None, None, 0
    faces = sorted(faces, key=lambda f: f[2] * f[3] * f[14], reverse=True)
    big = faces[0]
    # count only faces that are a real fraction of the main one (ignore people far in the background)
    n = sum(1 for f in faces if f[2] * f[3] > 0.35 * big[2] * big[3])
    box = [v / scale for v in big[:4]]
    eyes = ((big[4] + big[6]) / 2 / scale, (big[5] + big[7]) / 2 / scale)
    return box, eyes, n


def crop_one(src: Path, dst: Path) -> dict:
    from PIL import Image
    im = open_image(src)
    W, H = im.size
    box, eyes, n = detect_face(im)
    flags = []
    if box is None:
        side = min(W, H)
        left, top = (W - side) / 2, (H - side) * 0.15  # portrait photos: favour the top
        flags.append("no face found - centre crop, check it")
    else:
        x, y, fw, fh = box
        side = fh / TARGET_FACE_H
        if side > min(W, H):
            side = min(W, H)
            if fh / side > 0.52:
                flags.append("photo too tight - face larger than usual")
        cx = x + fw / 2
        left, top = cx - side / 2, eyes[1] - TARGET_EYE_Y * side
        cl, ct = min(max(left, 0), W - side), min(max(top, 0), H - side)
        if abs(cl - left) > 0.08 * side or abs(ct - top) > 0.08 * side:
            flags.append("face near photo edge - off-centre")
        left, top = cl, ct
        if n > 1:
            flags.append(f"{n} faces - used the largest, check it")
    if side < 250:
        flags.append(f"low resolution ({int(side)}px source)")
    out = im.crop((round(left), round(top), round(left + side), round(top + side)))
    out = out.resize((OUT_SIZE, OUT_SIZE), Image.LANCZOS)
    dst.parent.mkdir(parents=True, exist_ok=True)
    out.save(dst, "JPEG", quality=JPEG_QUALITY, optimize=True, progressive=True)  # no EXIF: strips phone GPS
    return {"src": str(src), "out": str(dst.relative_to(REPO)), "flags": flags,
            "kb": round(dst.stat().st_size / 1024)}


def preview(results: list[dict], path: Path):
    """Old vs new, both masked to circles like the member cards."""
    from PIL import Image, ImageDraw, ImageOps
    S, pad, lab = 160, 16, 44
    cols = 3
    rows = (len(results) + cols - 1) // cols or 1
    cw = 2 * S + pad * 3
    sheet = Image.new("RGB", (cols * cw, rows * (S + lab + pad) + pad), "white")
    d = ImageDraw.Draw(sheet)
    mask = Image.new("L", (S * 4, S * 4), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, S * 4, S * 4), fill=255)
    mask = mask.resize((S, S), Image.LANCZOS)

    def circ(p):
        try:
            return ImageOps.fit(open_image(p), (S, S))
        except Exception:
            return Image.new("RGB", (S, S), "#ddd")

    for i, r in enumerate(results):
        x0, y0 = (i % cols) * cw + pad, (i // cols) * (S + lab + pad) + pad
        old = BROTHERS / Path(r["out"]).name
        sheet.paste(circ(old) if old.exists() else Image.new("RGB", (S, S), "#eee"), (x0, y0), mask)
        sheet.paste(circ(REPO / r["out"]), (x0 + S + pad, y0), mask)
        d.text((x0, y0 + S + 4), f"{Path(r['out']).stem}   old -> new", fill="black")
        if r["flags"]:
            d.text((x0, y0 + S + 20), "; ".join(r["flags"])[:70], fill="#c00")
    sheet.save(path)


def cmd_process(args):
    if not MODEL.exists():
        sys.exit(f"Face model missing at {MODEL}")
    # Clearing can fail where deletes aren't allowed (e.g. Claude's linked folders), so stale files may
    # remain; that's fine because apply only uses the files listed in this run's report.json.
    shutil.rmtree(OUT, ignore_errors=True)
    OUT.mkdir(parents=True, exist_ok=True)
    jobs = []
    if args.local_dir:
        for f in sorted(Path(args.local_dir).iterdir()):
            if f.is_file() and not f.name.startswith("."):
                jobs.append((f, f.stem))
    else:
        pending = load_json(WORK / "pending.json", None)
        if pending is None:
            sys.exit("Nothing imported yet. Run `import` first.")
        overrides, members = load_json(OVERRIDES, {}), all_members()
        for p in pending:
            if p["superseded"]:
                continue
            stem = p["member"] or match_name(p["uploader"], members, overrides)[0]  # picks up new overrides
            if stem:
                jobs.append((REPO / p["file"], stem))
    results, failures = [], []
    for src, stem in jobs:
        try:
            results.append(crop_one(src, OUT / f"{stem}.jpg"))
        except Exception as e:  # unreadable upload, wrong file type, etc.
            failures.append({"src": str(src), "member": stem, "error": str(e)[:200]})
    if results:
        preview(results, WORK / "preview.png")
    report = {"cropped": len(results), "flagged": [r for r in results if r["flags"]],
              "failed": failures, "preview": ".headshots/preview.png" if results else None,
              "out_dir": ".headshots/out"}
    (WORK / "report.json").write_text(json.dumps({"results": results, **report}, indent=2))
    print(json.dumps(report, indent=2))


def cmd_apply(args):
    report = load_json(WORK / "report.json", {})
    outs = [REPO / r["out"] for r in report.get("results", [])]
    outs = [f for f in outs if f.exists()]
    if not outs:
        sys.exit("No crops from the last `process` run. Run `process` first.")
    skip = set(args.skip or [])
    written = []
    for f in outs:
        if f.stem in skip:
            continue
        shutil.copyfile(f, BROTHERS / f.name)
        written.append(f.name)
    pending = load_json(WORK / "pending.json", [])
    if pending and not args.local_dir_run:
        done = set(load_json(PROCESSED, []))
        applied = {Path(n).stem for n in written}
        overrides, members = load_json(OVERRIDES, {}), all_members()
        for p in pending:
            stem = p["member"] or match_name(p["uploader"], members, overrides)[0]
            if stem in applied:
                done.add(p["id"])  # superseded uploads of an applied person are done too
        PROCESSED.write_text(json.dumps(sorted(done), indent=2) + "\n")
    print(json.dumps({"updated": written, "skipped": sorted(skip)}, indent=2))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    i = sub.add_parser("import", help="unpack new photos from the Drive download into .headshots/inbox")
    i.add_argument("path", nargs="?", help="the downloaded .zip or folder (default: newest download)")
    p = sub.add_parser("process", help="crop into .headshots/out and build preview.png")
    p.add_argument("--local-dir", help="crop files named First_Last.<ext> from this folder instead of the form")
    a = sub.add_parser("apply", help="copy crops into src/assets/brothers")
    a.add_argument("--skip", nargs="*", help="First_Last stems to leave out")
    a.add_argument("--local-dir-run", action="store_true", help="don't touch processed.json")
    args = ap.parse_args()
    {"import": cmd_import, "process": cmd_process, "apply": cmd_apply}[args.cmd](args)


if __name__ == "__main__":
    main()
