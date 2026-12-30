# -*- coding: utf-8 -*-
"""Group a trip into photographed SCENARIOS, which is the unit Adobe's cap binds on.

WHY THIS EXISTS
---------------
Adobe accepts at most three variations of one photographed scenario, and that cap - not
quality - is what does most of the cutting on a travel batch. Batch 02 measured it:
**104 of 172 files sat in scenes already over cap, and zero files had a hard technical
failure.** Round 4 then showed part of the enforcement is automatic: 15 files came
back "Similar auto rejected", a label with no human attached.

So the scene count, not the frame count, is what a batch is really made of.

THE INVERSION THAT MAKES THIS WORK
----------------------------------
`burst_detect.py` found that whole-frame similarity is the WRONG test for a burst: two
frames of a pan correlate at 0.83 frame-wide while the autofocus window they are judged
on correlates at 0.10. The same measurement that fails there is exactly right here,
because a scenario IS the whole frame. One test, two questions, opposite answers:

    question                         right instrument          wrong instrument
    same shot taken twice?           the AF window at 1:1      the whole frame
    same photographed scenario?      the whole frame           the AF window

Measured on known cases: a pan across one hillside city scores +0.31 to +0.83, two
different subjects score 0.00, and an unrelated pair scores -0.01.

NOT the dHash in qc.py. The project measured it: frames that are visibly the same shot
score 92 on the 256-bit hash where unrelated frames score 127 and random is 128, so its
threshold of 46 can never fire. This is a different measurement, not a second attempt.

TIME ALONE IS NOT ENOUGH, AND NEITHER IS CONTENT ALONE
------------------------------------------------------
The 330-second rule over-splits: *"A five-minute pause spent swapping from
one camera body to another split one visit to one site into two scenes and doubled what the
cap allowed."* So this groups on content first and uses time only as a guard, and it
deliberately does NOT split on the camera - a body swap in the middle of one scene is
still one scene, which is the defect that observation describes.

Content alone over-merges instead: a long colonnade shot frame by frame chains A~B~C
even when A and C share nothing. Hence the guard, and hence `--max-span`, which caps how
long one scene may run before it is cut regardless of similarity.

WHAT IT IS NOT
--------------
It is not a selection. It proposes groups and counts what is over cap; which three
frames of a scenario survive is the contributor's call, and the playbook for that is in
`references/selection-playbook.md`. The pipeline eliminates what is provably
disqualified; it does not curate.

Usage:
  python harness/scene_group.py --survey out/survey/af_survey.tsv \\
      --out out/survey/scenes.json
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
from collections import Counter

import numpy as np
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "harness"))
from focus_rank import COLS, _parse_dt, _camera, focus_point  # noqa: E402

Image.MAX_IMAGE_PIXELS = None
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from config import EXIFTOOL          # $EXIFTOOL, else "exiftool" on PATH
SIG = (160, 107)          # the signature is this many pixels; see the module docstring


def load(survey, src):
    rows = []
    with open(survey, encoding="utf-8", errors="replace") as fh:
        for line in fh:
            p = line.rstrip("\n").split("\t")
            if len(p) < len(COLS):
                p += ["-"] * (len(COLS) - len(p))
            r = dict(zip(COLS, p))
            r["path"] = os.path.join(src, r["Directory"], r["FileName"])
            r["stem"] = os.path.splitext(r["FileName"])[0]
            r["dt"] = _parse_dt(r)
            r["cam"] = _camera(r)
            r["fp"] = focus_point(r)
            if r["dt"]:
                rows.append(r)
    rows.sort(key=lambda r: r["dt"])          # time order across ALL cameras, see above
    return rows


def ensure_previews(rows, work):
    """Extract any preview not already cached, in ONE exiftool process."""
    os.makedirs(work, exist_ok=True)
    missing = [r["path"] for r in rows
               if not os.path.exists(os.path.join(work, r["stem"] + ".jpg"))]
    if not missing:
        return 0
    fd, lst = tempfile.mkstemp(suffix=".txt", text=True)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write("\n".join(missing))
    try:
        subprocess.run([EXIFTOOL, "-b", "-PreviewImage", "-w!",
                        os.path.join(work, "%f.jpg"), "-@", lst],
                       stdin=subprocess.DEVNULL, capture_output=True)
    finally:
        os.unlink(lst)
    return len(missing)


def signature(jpg):
    try:
        im = Image.open(jpg).convert("L").resize(SIG, Image.LANCZOS)
    except Exception:                                          # noqa: BLE001
        return None
    a = np.asarray(im, dtype=np.float32)
    a -= a.mean()
    sd = a.std()
    return None if sd < 1e-3 else (a / sd).ravel()


def group(rows, sigs, thresh, gap, max_span):
    """Chain consecutive frames into scenes. Returns a list of lists of records."""
    scenes, cur, started = [], [], None
    for r in rows:
        if not cur:
            cur, started = [r], r["dt"]
            continue
        prev = cur[-1]
        dt = (r["dt"] - prev["dt"]).total_seconds()
        sa, sb = sigs.get(prev["stem"]), sigs.get(r["stem"])
        corr = float(np.dot(sa, sb) / sa.size) if sa is not None and sb is not None else -1.0
        span = (r["dt"] - started).total_seconds()
        if corr >= thresh and dt <= gap and span <= max_span:
            cur.append(r)
        else:
            scenes.append(cur)
            cur, started = [r], r["dt"]
    if cur:
        scenes.append(cur)
    return scenes


def sheet(scene, work, out_dir, idx, cols=6, cell=210):
    """A contact sheet for one scene, so the grouping can be judged by eye.

    The frames are the previews already on disk, so this costs nothing but the paste.
    A scene that reads as one scenario at a glance is one; a sheet that obviously holds
    three different subjects is the threshold telling you it is set too low.
    """
    from PIL import ImageDraw
    os.makedirs(out_dir, exist_ok=True)
    n = len(scene)
    rows_n = (n + cols - 1) // cols
    sh = Image.new("RGB", (cols * cell, rows_n * (cell + 16) + 20), (18, 18, 20))
    d = ImageDraw.Draw(sh)
    d.text((6, 4), "scene %d - %d frames - %s - %.1f min"
           % (idx, n, scene[0]["dt"].strftime("%m-%d %H:%M"),
              (scene[-1]["dt"] - scene[0]["dt"]).total_seconds() / 60.0),
           fill=(200, 200, 200))
    for i, r in enumerate(scene):
        p = os.path.join(work, r["stem"] + ".jpg")
        x, y = (i % cols) * cell, 20 + (i // cols) * (cell + 16)
        try:
            im = Image.open(p).convert("RGB")
            im.thumbnail((cell - 4, cell - 4), Image.LANCZOS)
            sh.paste(im, (x + 2, y + 2))
        except Exception:                                      # noqa: BLE001
            pass
        d.text((x + 4, y + cell), "%s %s" % (r["stem"], r["FocalLength"]), fill=(170, 170, 170))
    sh.save(os.path.join(out_dir, "scene_%03d_n%02d.png" % (idx, n)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--survey", required=True)
    ap.add_argument("--src", required=True,
                    help="folder of originals to read (never written to)")
    ap.add_argument("--out", required=True)
    ap.add_argument("--work", default=os.path.join(tempfile.gettempdir(), "burst_detect_pv"),
                    help="preview cache; burst_detect.py fills the same folder")
    ap.add_argument("--corr", type=float, default=0.55,
                    help="whole-frame correlation at or above this continues a scene")
    ap.add_argument("--gap", type=float, default=330.0,
                    help="seconds; the project's existing scene rule, used only as a guard")
    ap.add_argument("--max-span", type=float, default=1800.0,
                    help="seconds a single scene may run before it is cut regardless")
    ap.add_argument("--cap", type=int, default=3, help="Adobe's variations-per-scenario cap")
    ap.add_argument("--sheets", help="write a contact sheet per over-cap scene here")
    ap.add_argument("--sweep", action="store_true",
                    help="print scene counts across a range of thresholds and stop")
    args = ap.parse_args()

    rows = load(args.survey, args.src)
    n = ensure_previews(rows, args.work)
    if n:
        print("extracted %d previews that were not cached" % n)
    sigs = {}
    for r in rows:
        s = signature(os.path.join(args.work, r["stem"] + ".jpg"))
        if s is not None:
            sigs[r["stem"]] = s
    print("%d frames, %d signatures" % (len(rows), len(sigs)))

    if args.sweep:
        print("\n%-8s %8s %9s %12s %14s" % ("corr", "scenes", "median", "over cap", "frames over"))
        for t in (0.30, 0.40, 0.50, 0.55, 0.60, 0.70, 0.80):
            sc = group(rows, sigs, t, args.gap, args.max_span)
            over = [s for s in sc if len(s) > args.cap]
            sizes = sorted(len(s) for s in sc)
            print("%-8.2f %8d %9d %12d %14d"
                  % (t, len(sc), sizes[len(sizes) // 2], len(over),
                     sum(len(s) - args.cap for s in over)))
        return

    scenes = group(rows, sigs, args.corr, args.gap, args.max_span)
    over = [s for s in scenes if len(s) > args.cap]
    sizes = Counter(len(s) for s in scenes)

    print("\n%d SCENES from %d frames at corr >= %.2f" % (len(scenes), len(rows), args.corr))
    print("\n%-14s %7s" % ("scene size", "count"))
    for k in sorted(sizes):
        label = "%d frame%s" % (k, "" if k == 1 else "s")
        print("   %-11s %7d  %s" % (label, sizes[k], "#" * min(50, sizes[k] // 4)))

    keep = sum(min(len(s), args.cap) for s in scenes)
    print("\nAdobe's cap is %d variations of one scenario." % args.cap)
    print("   scenes over cap      %5d" % len(over))
    print("   frames above the cap %5d   <- cannot all ship, whatever they look like"
          % (len(rows) - keep))
    print("   frames the cap allows%5d   <- the real size of this trip" % keep)

    out = []
    for i, s in enumerate(sorted(scenes, key=lambda s: -len(s))):
        out.append({
            "scene": i,
            "n": len(s),
            "over_cap": len(s) > args.cap,
            "start": s[0]["dt"].isoformat(),
            "end": s[-1]["dt"].isoformat(),
            "span_s": round((s[-1]["dt"] - s[0]["dt"]).total_seconds(), 1),
            "cameras": sorted({r["cam"] for r in s}),
            "dirs": sorted({r["Directory"] for r in s}),
            "focal": sorted({r["FocalLength"] for r in s}),
            "frames": [r["stem"] for r in s],
        })
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as fh:
        json.dump({"corr": args.corr, "gap": args.gap, "cap": args.cap, "scenes": out}, fh, indent=1)

    if args.sheets:
        big = sorted(scenes, key=lambda s: -len(s))
        for i, sc in enumerate(s for s in big if len(s) > args.cap):
            sheet(sc, args.work, args.sheets, i)
        print("\ncontact sheets for %d over-cap scenes in %s"
              % (len(over), args.sheets))

    cross = [s for s in out if len(s["cameras"]) > 1]
    if cross:
        print("\n%d scenes span more than one camera - these are the ones a camera-swap"
              "\nsplit would have double-counted, which is the batch-02 defect." % len(cross))
    print("\nwrote %s" % args.out)


if __name__ == "__main__":
    main()
