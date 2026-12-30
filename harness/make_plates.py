# -*- coding: utf-8 -*-
"""Render plates and labeled contact sheets for a candidate folder.

Two outputs, for two different jobs:

* **Plates**, one JPEG per frame at `--plate` px on the long edge. Big enough to read
  a composition and spot a figure, small enough to look at a hundred of them. These
  feed the review page and the session's own eyes.
* **Contact sheets**, `--cols` x `--rows` grids with **the filename burned into every
  cell**, grouped by a key read from a JSON sidecar. Labels are not decoration: an
  unlabelled sheet is how a frame, a duplicate of an already-refused frame, got into
  a proposal.

A sheet is for grouping subjects and spotting repetition. It is **not** enough to find
a person at a frame edge, which is a documented failure of this project: a 150 px
figure in an 8192 px frame is 3 px on a sheet. Use the plates for that, and say what
could not be verified rather than asserting it.

Decoding uses `Image.draft`, which lets libjpeg scale during the DCT pass, so a 50 MP
frame costs a fraction of a full decode. That is what makes a 240-file folder cheap
enough to render in one pass, single process.

Usage:
  python harness/make_plates.py --src FOLDER --out out/analysis --plate 1400
  python harness/make_plates.py --src FOLDER --out out/analysis --sheets \
      --group out/analysis/groups.json --cols 4 --rows 3
"""

from __future__ import annotations

import argparse
import json
import os

from PIL import Image, ImageDraw, ImageFont

Image.MAX_IMAGE_PIXELS = None

LABEL_H = 22
SHEET_BG = (24, 24, 24)
LABEL_FG = (255, 255, 255)


def _font(size=15):
    for name in ("arialbd.ttf", "arial.ttf", "DejaVuSans-Bold.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default()


def jpegs(folder):
    return sorted(f for f in os.listdir(folder) if f.lower().endswith((".jpg", ".jpeg")))


def load_small(path, box):
    im = Image.open(path)
    im.draft("RGB", (box * 2, box * 2))
    im = im.convert("RGB")
    im.thumbnail((box, box), Image.LANCZOS)
    return im


def render_plates(src, out_dir, files, plate, quality=82):
    os.makedirs(out_dir, exist_ok=True)
    total, made = 0, 0
    for f in files:
        dst = os.path.join(out_dir, os.path.splitext(f)[0] + ".jpg")
        if not os.path.exists(dst):
            load_small(os.path.join(src, f), plate).save(
                dst, "JPEG", quality=quality, optimize=True)
            made += 1
        total += os.path.getsize(dst)
    return made, total


def render_sheets(src, out_dir, groups, cols, rows, cell, labels=None):
    """groups: {group_name: [filename, ...]}. labels: {filename: extra text}."""
    os.makedirs(out_dir, exist_ok=True)
    font = _font(15)
    written = []
    for name, files in groups.items():
        per = cols * rows
        pages = [files[i:i + per] for i in range(0, len(files), per)] or [[]]
        for pi, page in enumerate(pages, 1):
            W = cols * cell
            H = rows * (cell + LABEL_H)
            sheet = Image.new("RGB", (W, H), SHEET_BG)
            draw = ImageDraw.Draw(sheet)
            for i, f in enumerate(page):
                cx, cy = (i % cols) * cell, (i // cols) * (cell + LABEL_H)
                try:
                    im = load_small(os.path.join(src, f), cell)
                except Exception as exc:                      # noqa: BLE001
                    draw.text((cx + 4, cy + 4), f"{f}: {exc}", font=font, fill=LABEL_FG)
                    continue
                sheet.paste(im, (cx + (cell - im.width) // 2,
                                 cy + (cell - im.height) // 2))
                tag = f
                if labels and f in labels:
                    tag = f"{f}  {labels[f]}"
                draw.text((cx + 4, cy + cell + 3), tag, font=font, fill=LABEL_FG)
            safe = "".join(c if c.isalnum() or c in "-_" else "_" for c in name)
            suffix = f"_{pi}" if len(pages) > 1 else ""
            dst = os.path.join(out_dir, f"sheet_{safe}{suffix}.jpg")
            sheet.save(dst, "JPEG", quality=84, optimize=True)
            written.append((dst, len(page)))
    return written


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--plate", type=int, default=1400)
    ap.add_argument("--sheets", action="store_true")
    ap.add_argument("--group", default=None,
                    help="JSON {group: [filename,...]}; without it, one sheet per folder")
    ap.add_argument("--labels", default=None, help="JSON {filename: 'extra label text'}")
    ap.add_argument("--cols", type=int, default=4)
    ap.add_argument("--rows", type=int, default=3)
    ap.add_argument("--cell", type=int, default=520)
    ap.add_argument("--only", default=None, help="text file of filenames, one per line")
    a = ap.parse_args(argv)

    files = jpegs(a.src)
    if a.only:
        keep = {l.strip() for l in open(a.only, encoding="utf-8") if l.strip()}
        files = [f for f in files if f in keep]

    if a.sheets:
        groups = (json.load(open(a.group, encoding="utf-8")) if a.group
                  else {os.path.basename(a.src.rstrip("/\\")): files})
        labels = json.load(open(a.labels, encoding="utf-8")) if a.labels else None
        out_dir = os.path.join(a.out, "sheets")
        written = render_sheets(a.src, out_dir, groups, a.cols, a.rows, a.cell, labels)
        for dst, n in written:
            print(f"{dst}  {n} frames")
        print(f"{len(written)} sheets in {out_dir}")
    else:
        out_dir = os.path.join(a.out, "img")
        made, total = render_plates(a.src, out_dir, files, a.plate)
        print(f"{len(files)} plates in {out_dir} ({made} new), {total/1e6:.1f} MB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
