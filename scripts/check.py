#!/usr/bin/env python3
"""
Sanity checks for the KTP site. Runs on every pull request; run it locally with `npm run check`.

Errors (fail the check):
  - a current member (exec board, chairs, brothers) has no photo
  - a member is missing firstName/lastName, or a brother has an unknown pledge class
  - a headshot isn't square, is larger than 250 KB, or isn't a real JPEG
Warnings (printed only):
  - photos in public/img/brothers that no member uses
  - the same person listed twice in one section

Fix photo problems with scripts/headshots/update_headshots.py (or /update-pictures in Claude).
"""
import json
import sys
from pathlib import Path

from PIL import Image

REPO = Path(__file__).resolve().parents[1]
MEMBERS = REPO / "src" / "data" / "members.json"
PHOTOS = REPO / "public" / "img" / "brothers"
MAX_KB = 250

GREEK = ["Alpha", "Beta", "Gamma", "Delta", "Epsilon", "Zeta", "Eta", "Theta", "Iota", "Kappa",
         "Lambda", "Mu", "Nu", "Xi", "Omicron", "Pi", "Rho", "Sigma", "Tau", "Upsilon", "Phi",
         "Chi", "Psi", "Omega"]

errors, warnings = [], []
data = json.loads(MEMBERS.read_text())


def stem(p):
    return f"{p.get('firstName', '?')}_{p.get('lastName', '?')}"


current = []
for section in ("execBoard", "chairs", "brothers"):
    seen = set()
    for i, p in enumerate(data.get(section, [])):
        if not p.get("firstName") or not p.get("lastName"):
            errors.append(f"{section}[{i}] is missing firstName or lastName")
            continue
        if stem(p) in seen:
            warnings.append(f"{stem(p)} is listed twice in {section}")
        seen.add(stem(p))
        current.append(p)
        if section == "brothers" and p.get("pledgeClass") not in GREEK:
            errors.append(f"{stem(p)} has unknown pledgeClass {p.get('pledgeClass')!r}")

alumni = [p for group in data.get("alumni", {}).values() for p in group]
photos = {f.stem: f for f in PHOTOS.glob("*.jpg")}

for p in current:
    if stem(p) not in photos:
        errors.append(f"{stem(p)} has no photo (expected public/img/brothers/{stem(p)}.jpg)")

for name, f in sorted(photos.items()):
    kb = f.stat().st_size / 1024
    try:
        with Image.open(f) as im:
            w, h, fmt = im.width, im.height, im.format
    except Exception:
        errors.append(f"{f.name} can't be opened as an image")
        continue
    if fmt != "JPEG":
        errors.append(f"{f.name} is really a {fmt}, not a JPEG")
    if abs(w - h) > 2:
        errors.append(f"{f.name} isn't square ({w}x{h})")
    if kb > MAX_KB:
        errors.append(f"{f.name} is {kb:.0f} KB (max {MAX_KB})")

used = {stem(p) for p in current + alumni}
for name in sorted(set(photos) - used):
    warnings.append(f"{name}.jpg isn't used by any member")

for w in warnings:
    print(f"warning: {w}")
for e in errors:
    print(f"ERROR: {e}")
print(f"\n{len(current)} current members, {len(photos)} photos: "
      f"{len(errors)} error(s), {len(warnings)} warning(s)")
sys.exit(1 if errors else 0)
