# -*- coding: utf-8 -*-
"""Rank the frames of a burst by how sharp they are AT THE POINT THE CAMERA FOCUSED.

WHY THIS EXISTS
---------------
the contributor shoots the same framing two or three times as focus insurance and wants the
best one kept. That is a RELATIVE question - which of these three is sharpest - and it
is not the question any available tool answers:

  * Lightroom's Assisted Culling scores "is this sharp enough" against a threshold, is
    trained on people and eyes, and will give three near-identical frames of a carved
    stele much the same number. A threshold does not rank inside a burst.
  * A Laplacian or an acuity measure on a CENTER crop measures the wrong part of the
    picture whenever the camera focused somewhere else. On the one trip that is
    **599 frames of 2,863**, one in five, measured rather than assumed.

The cameras already recorded where they focused, so use that.

    Canon CR3   AFAreaXPositions[AFPointsInFocus] + AFImageWidth/2   (center-relative)
    Sony ARW    FocusLocation = width height x y                     (absolute pixels)

Coverage on the one trip, measured 2026-12-03: **2,863 of 2,908 frames, 98%.**
The 45 misses are the 360 camera, which is fixed focus and has no point to report.

WHAT IT MEASURES AND WHY THAT METRIC
------------------------------------
`acuity_p10` from qc.py, unchanged and re-used rather than re-invented: the 10th
percentile of the 10-90% edge rise distance in pixels, over the strongest edges in the
measured window. Lower is sharper. It is the statistic the project already grades on and
already understands - see "The acuity gate grades acuity_p10" in the reference notes, and do not
quote acuity_median instead, which reads 0.3 to 0.5 px higher on the same file.

It is measured on a window around the focus point, at 1:1, never on a downsized preview.
Sweeping a frame through a resampler changes this kind of number by a factor of two
depending on the kernel, which the noise work already established, so a preview-derived
ranking can hand back the soft frame.

WHY THE EMBEDDED JPEG IS LEGITIMATE HERE AND A PREVIEW IS NOT
-------------------------------------------------------------
A Canon CR3 carries a **full-resolution** embedded JPEG: 8192x5464 on this body, the
same pixel dimensions as the raw. It is camera-processed - sharpened, noise-reduced -
but every frame of one burst gets the IDENTICAL processing, so the ranking between them
is unaffected even though the absolute number is not comparable to a qc.py run on a
developed export. That is the whole justification, and it is why the number this script
reports is called `focus_acuity` and not `acuity_p10`: same metric, different pipeline,
not interchangeable.

Sony ARW is different and is NOT handled this way. Its embedded preview is 1616x1080
against a 5472x3648 original, a scale of 0.30, which takes a one-pixel focus difference
down to a third of a pixel and below the measurement floor. **This script refuses to
measure those rather than returning a number it cannot stand behind**; they come back
flagged `preview_too_small` and need a raw decoder.

WHAT IT WILL NOT DO
-------------------
- It does not delete, reject or flag anything. It writes a proposal to JSON and draws a
  strip per burst so the pick can be checked by eye. Held files are never deleted, and a
  repair is verified by looking at it.
- It does not claim the sharpest frame is the best frame. Eyes shut, a person walked in,
  the flag moved. The pick is a starting point for the owner's eye, never a verdict.
- It does not break ties it cannot see. Two frames within `--tie` of each other are
  reported as a tie, the first is kept, and the burst is flagged for the owner. Round 4
  measured that this project reads far too much into small differences.

Usage:
  python harness/focus_rank.py --survey out/survey/af_survey.tsv --sample 15 \\
      --out out/survey/focus.json --sheets out/survey/bursts
  python harness/focus_rank.py --survey ... --out ... --jobs 2        # the whole trip
"""
from __future__ import annotations

import argparse
import json
import math
import re
import os
import subprocess
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timedelta

import numpy as np
from PIL import Image, ImageDraw

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "harness"))
import qc  # noqa: E402  - for luma() and edge_metrics(), deliberately the same code

Image.MAX_IMAGE_PIXELS = None

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from config import EXIFTOOL          # $EXIFTOOL, else "exiftool" on PATH

# The columns written by the survey pass, in order.
COLS = ["FileName", "Directory", "DateTimeOriginal", "SubSec", "ISO", "FocalLength",
        "LensID", "ImageWidth", "ImageHeight", "AFImageWidth", "AFImageHeight",
        "ValidAFPoints", "AFPointsInFocus", "AFAreaX", "AFAreaY", "FocusLocation",
        "Title"]

WINDOW = 768          # the measured square, in original pixels, centered on the AF point
MIN_EDGES = 40        # below this the window held no real step edges; widen and retry
PREVIEW_MIN = 0.85    # embedded JPEG must be at least this fraction of the full width


# ---------------------------------------------------------------------------
# reading the survey
# ---------------------------------------------------------------------------
def _d(v):
    return v not in ("-", "", None)


def load_survey(path, src_root):
    rows = []
    with open(path, encoding="utf-8", errors="replace") as fh:
        for line in fh:
            p = line.rstrip("\n").split("\t")
            if len(p) < len(COLS):
                p += ["-"] * (len(COLS) - len(p))
            r = dict(zip(COLS, p))
            r["path"] = os.path.join(src_root, r["Directory"], r["FileName"])
            r["stem"] = os.path.splitext(r["FileName"])[0]
            r["dt"] = _parse_dt(r)
            r["cam"] = _camera(r)
            r["fp"] = focus_point(r)
            rows.append(r)
    return [r for r in rows if r["dt"]]


_TZ = re.compile(r"([+-]\d{2}:\d{2})\s*$")


def _parse_dt(r):
    """Camera-clock time, to a hundredth of a second where the file carries one.

    The trailing offset has to be stripped explicitly, not split off at '+': both
    cameras on this trip wrote '-04:00', and splitting on '+' silently dropped every
    Sony frame on the floor because it has no subsecond field to partition on either.
    The offset itself is kept in r["tzoff"]: it says the bodies were still on EDT in
    late November, so Turkish local time is camera time + 7h, not + 8h.
    """
    s = r["SubSec"] if _d(r["SubSec"]) else r["DateTimeOriginal"]
    if not _d(s):
        return None
    s = s.strip()
    m = _TZ.search(s)
    r["tzoff"] = m.group(1) if m else None
    s = _TZ.sub("", s).strip()
    base, _, frac = s.partition(".")
    try:
        t = datetime.strptime(base, "%Y:%m:%d %H:%M:%S")
    except ValueError:
        return None
    if frac[:2].isdigit():
        t += timedelta(milliseconds=int(frac[:2]) * 10)
    return t


def _camera(r):
    d = r["Directory"].upper()
    return "Canon" if "CANON" in d else ("Sony" if "SONY" in d else "360")


def focus_point(r):
    """Where the camera focused, in original pixels. None when it did not say.

    Canon stores one entry per AF point, center-relative, and names the in-focus one in
    AFPointsInFocus; (0, 0) there is a genuine center-focus shot, not missing data, and
    reading the whole array as "all zeros" was my own first mistake with it.
    """
    if _d(r["FocusLocation"]):                       # Sony: absolute, already in pixels
        f = r["FocusLocation"].split()
        if len(f) == 4:
            try:
                w, h, x, y = (int(v) for v in f)
                if 0 < x <= w and 0 < y <= h:
                    return x, y
            except ValueError:
                pass
        return None
    if _d(r["AFAreaX"]) and _d(r["AFImageWidth"]):   # Canon: center-relative
        try:
            idx = int(r["AFPointsInFocus"]) if r["AFPointsInFocus"].isdigit() else 0
            xs, ys = r["AFAreaX"].split(), r["AFAreaY"].split()
            w, h = int(r["AFImageWidth"]), int(r["AFImageHeight"])
            if idx < len(xs) and idx < len(ys):
                return w // 2 + int(xs[idx]), h // 2 + int(ys[idx])
        except (ValueError, IndexError):
            return None
    return None


# ---------------------------------------------------------------------------
# bursts
# ---------------------------------------------------------------------------
def group_bursts(rows, gap):
    """Consecutive frames, same camera, same focal length, within `gap` seconds.

    Focal length is part of the test because the Canon half of this trip was shot
    entirely on one lens, so a focal change inside four seconds is a different shot
    rather than another go at the same one. Perceptual hashing is NOT used: the
    project measured its dHash detector and the threshold can never fire.
    """
    out, cur = [], []
    for r in sorted(rows, key=lambda r: (r["cam"], r["dt"])):
        if cur:
            p = cur[-1]
            same = (r["cam"] == p["cam"]
                    and (r["dt"] - p["dt"]).total_seconds() <= gap
                    and r["FocalLength"] == p["FocalLength"])
            if not same:
                out.append(cur)
                cur = []
        cur.append(r)
    if cur:
        out.append(cur)
    return out


# ---------------------------------------------------------------------------
# measurement
# ---------------------------------------------------------------------------
def _extract(path):
    """The embedded full-size JPEG, as bytes. None when there is not one."""
    for tag in ("-JpgFromRaw", "-PreviewImage"):
        try:
            p = subprocess.run([EXIFTOOL, "-b", tag, path],
                               stdin=subprocess.DEVNULL, capture_output=True, timeout=60)
        except (OSError, subprocess.TimeoutExpired):
            return None
        if p.returncode == 0 and len(p.stdout) > 50000:
            return p.stdout
    return None


def measure(rec):
    """focus_acuity for one frame. Returns a dict; never raises."""
    out = {"stem": rec["stem"], "path": rec["path"], "focus_acuity": None,
           "n_edges": 0, "note": None, "fp": rec["fp"], "window": None}
    if not rec["fp"]:
        out["note"] = "no_focus_point"
        return out
    blob = _extract(rec["path"])
    if blob is None:
        out["note"] = "no_embedded_jpeg"
        return out
    import io as _io
    try:
        im = Image.open(_io.BytesIO(blob))
        im.load()
    except Exception as exc:                                   # noqa: BLE001
        out["note"] = "decode_failed:%s" % type(exc).__name__
        return out

    try:
        full_w = int(rec["ImageWidth"])
    except ValueError:
        full_w = im.size[0]
    if im.size[0] < PREVIEW_MIN * full_w:
        # See the module docstring. A 0.30-scale preview cannot separate a one-pixel
        # focus difference, so returning a number here would be inventing one.
        out["note"] = "preview_too_small:%dx%d_vs_%d" % (im.size[0], im.size[1], full_w)
        return out

    sx = im.size[0] / float(full_w)
    cx, cy = int(rec["fp"][0] * sx), int(rec["fp"][1] * sx)

    for win in (WINDOW, WINDOW * 2):
        half = win // 2
        l = max(0, min(im.size[0] - win, cx - half))
        t = max(0, min(im.size[1] - win, cy - half))
        crop = im.crop((l, t, l + win, t + win)).convert("RGB")
        rgb = np.asarray(crop)
        m = qc.edge_metrics(qc.luma(rgb), rgb, n_edges=1200, half=6.0)
        n = int(m.get("n_edges") or 0)
        if n >= MIN_EDGES and m.get("acuity_p10") == m.get("acuity_p10"):
            out.update(focus_acuity=round(float(m["acuity_p10"]), 4), n_edges=n,
                       window=[l, t, win])
            if win != WINDOW:
                out["note"] = "widened_window"
            return out
        out["window"] = [l, t, win]
    out["note"] = "too_few_edges"
    return out


# ---------------------------------------------------------------------------
# ranking
# ---------------------------------------------------------------------------
def rank(group, results, tie, shift_frac):
    """Pick a winner for one burst, or decline to."""
    got = [results[r["stem"]] for r in group]
    scored = [g for g in got if g["focus_acuity"] is not None]
    rec = {"burst": [g["stem"] for g in got],
           "n": len(got),
           "scores": {g["stem"]: g["focus_acuity"] for g in got},
           "notes": {g["stem"]: g["note"] for g in got if g["note"]},
           "winner": None, "tied_with": [], "flag": None}

    # Recomposition: if the camera's focus point moved a long way between frames, the
    # measured windows hold different subjects and the comparison is not like for like.
    pts = [g["fp"] for g in got if g["fp"]]
    if len(pts) > 1:
        w = max(1, int(group[0]["ImageWidth"]) if group[0]["ImageWidth"].isdigit() else 8192)
        spread = max(math.hypot(a[0] - b[0], a[1] - b[1]) for a in pts for b in pts)
        if spread > shift_frac * w:
            rec["flag"] = "recomposed:%dpx" % int(spread)

    if len(scored) < 2:
        rec["flag"] = rec["flag"] or "not_measurable"
        if len(scored) == 1:
            rec["winner"] = scored[0]["stem"]
        return rec

    scored.sort(key=lambda g: g["focus_acuity"])
    best = scored[0]
    rec["winner"] = best["stem"]
    rec["tied_with"] = [g["stem"] for g in scored[1:]
                        if g["focus_acuity"] - best["focus_acuity"] <= tie]
    if rec["tied_with"]:
        rec["flag"] = rec["flag"] or "tie"
    return rec


# ---------------------------------------------------------------------------
# the proof sheet, which is the point
# ---------------------------------------------------------------------------
def strip(group, results, rec, out_dir, cell=380):
    """One PNG per burst: every frame's focus-point crop at 1:1, side by side.

    This is not decoration. The pick has to be checkable in two seconds by the only
    person who was there, and a number in a JSON file is not checkable.
    """
    os.makedirs(out_dir, exist_ok=True)
    got = [results[r["stem"]] for r in group]
    sheet = Image.new("RGB", (cell * len(got), cell + 34), (18, 18, 20))
    draw = ImageDraw.Draw(sheet)
    for i, (r, g) in enumerate(zip(group, got)):
        x0 = i * cell
        tile = Image.new("RGB", (cell, cell), (34, 34, 38))
        if g["window"]:
            blob = _extract(r["path"])
            if blob:
                import io as _io
                try:
                    im = Image.open(_io.BytesIO(blob))
                    l, t, win = g["window"]
                    tile = (im.crop((l, t, l + win, t + win))
                              .convert("RGB").resize((cell, cell), Image.LANCZOS))
                except Exception:                              # noqa: BLE001
                    pass
        sheet.paste(tile, (x0, 0))
        mark = "PICK" if g["stem"] == rec["winner"] else ""
        if g["stem"] in rec["tied_with"]:
            mark = "tie"
        score = "%.3f" % g["focus_acuity"] if g["focus_acuity"] is not None else (g["note"] or "-")
        color = (120, 230, 140) if mark == "PICK" else (
            (230, 200, 110) if mark == "tie" else (190, 190, 190))
        draw.rectangle([x0, cell, x0 + cell - 1, cell + 33], fill=(18, 18, 20))
        draw.text((x0 + 8, cell + 4), "%s  %s  %s" % (g["stem"], score, mark), fill=color)
        if mark == "PICK":
            draw.rectangle([x0 + 1, 1, x0 + cell - 2, cell - 2], outline=(120, 230, 140), width=3)
    name = "%s_%s.png" % (group[0]["dt"].strftime("%m%d_%H%M%S"), group[0]["stem"])
    sheet.save(os.path.join(out_dir, name))
    return name


# ---------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--survey", required=True, help="the exiftool TSV from the survey pass")
    ap.add_argument("--src", default=r"<RAW_FOLDER>",
                    help="root the survey's Directory column is relative to (READ ONLY)")
    ap.add_argument("--out", required=True)
    ap.add_argument("--sheets", help="write one proof strip per burst into this folder")
    ap.add_argument("--gap", type=float, default=4.0, help="burst gap in seconds")
    ap.add_argument("--tie", type=float, default=0.05,
                    help="two frames within this many px of rise distance are a tie")
    ap.add_argument("--shift", type=float, default=0.08,
                    help="focus-point spread over this fraction of frame width = recomposed")
    ap.add_argument("--sample", type=int, default=0,
                    help="measure only the first N multi-frame bursts, for validation")
    ap.add_argument("--jobs", type=int, default=2,
                    help="worker processes. NEVER above 2 on this machine.")
    args = ap.parse_args()

    if args.jobs > 2:
        sys.exit("refusing --jobs above 2: it makes the machine unusable. See the reference notes.")

    rows = load_survey(args.survey, args.src)
    bursts = [g for g in group_bursts(rows, args.gap) if len(g) > 1]
    print("%d frames, %d multi-frame bursts at a %.0f s gap, %d frames inside them"
          % (len(rows), len(bursts), args.gap, sum(len(g) for g in bursts)))
    if args.sample:
        bursts = bursts[:args.sample]
        print("measuring the first %d only (--sample)" % len(bursts))

    todo = [r for g in bursts for r in g]
    print("measuring %d frames with %d worker(s)..." % (len(todo), args.jobs))
    results = {}
    if args.jobs > 1:
        with ProcessPoolExecutor(max_workers=args.jobs) as ex:
            for i, m in enumerate(ex.map(measure, todo, chunksize=4), 1):
                results[m["stem"]] = m
                if i % 25 == 0:
                    print("   %d/%d" % (i, len(todo)), flush=True)
    else:
        for i, r in enumerate(todo, 1):
            results[r["stem"]] = measure(r)
            if i % 25 == 0:
                print("   %d/%d" % (i, len(todo)), flush=True)

    out = []
    for g in bursts:
        rec = rank(g, results, args.tie, args.shift)
        if args.sheets:
            rec["sheet"] = strip(g, results, rec, args.sheets)
        out.append(rec)

    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as fh:
        json.dump({"gap": args.gap, "tie": args.tie, "bursts": out}, fh, indent=1)

    flags = Counter(r["flag"] for r in out if r["flag"])
    notes = Counter(n for r in out for n in r["notes"].values())
    picked = sum(1 for r in out if r["winner"])
    dropped = sum(r["n"] - 1 for r in out if r["winner"])
    print("\n%d bursts, %d with a pick, %d frames would collapse away" % (len(out), picked, dropped))
    if flags:
        print("flags:  " + ", ".join("%s=%d" % kv for kv in flags.most_common()))
    if notes:
        print("notes:  " + ", ".join("%s=%d" % kv for kv in notes.most_common()))
    print("\nwrote %s" % args.out)
    if args.sheets:
        print("proof strips in %s - LOOK AT THESE before trusting any of it" % args.sheets)


if __name__ == "__main__":
    main()
