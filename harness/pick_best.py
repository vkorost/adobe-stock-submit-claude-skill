# -*- coding: utf-8 -*-
"""Of two or three goes at the same picture, say which one is sharpest. Show the proof.

THE JOB
-------
the contributor: *"I usually shoot in pairs or triples to make sure I get at least one of them
with good focus... can you still help me to select the best of the two/three same images
series?"*

That is the whole scope. It does not pick what is worth submitting - the owner does
that - and
it does not touch anything. It proposes, and it draws a side-by-side so the proposal can
be overruled in two seconds.

TWO FAILED PREDECESSORS, KEPT FOR THEIR FAILURE RECORDS
--------------------------------------------------------
`focus_rank.py` grouped by capture time and focal length. On a 300 mm walk along the
Izmir hillside that grouped a RECOMPOSE into a "burst": the frames overlap, so they
group, but 154 px of camera movement slid a different building under the autofocus
point, and it confidently reported which of two different buildings was sharper.

`burst_detect.py` then gated on the correlation of the autofocus window, which fixed
that and broke something else: it is far too strict. On one wide-angle contact sheet,
five pairs that are VISIBLY the same shot taken twice scored 0.42, 0.45, -0.15, 0.07 and
0.27 and were all rejected, because on a wide handheld frame a few pixels of sway moves
the whole window. It undercounted repeats by a wide margin.

THE INSTRUMENT THAT WORKS, AND WHY
-----------------------------------
Neither question is really "how similar are these". It is "how far did the frame move",
and phase correlation measures exactly that. Measured on known cases:

    pair                        shift      confidence   what it is
    5736 + 5737                 0.03%        0.996      same shot, twice
    6007 + 6008                 0.26%        0.915      same shot, twice
    7473 + 7474                 0.60%        0.981      same shot, twice
    7471 + 7472                 1.60%        0.784      same subject, recomposed
    4950 + 4951                 1.88%        0.978      same subject, recomposed
    7472 + 7473                 1.43%        0.024      DIFFERENT view
    5988 + 5989                26.3%        -0.000      different scene

**Confidence says whether it is the same scene at all** - 0.78 to 0.996 inside a scene
against 0.02 and 0.00 across scenes. **Shift says whether the camera stayed put.**

AND THE SHIFT IS NOT ONLY A FILTER, IT IS A CORRECTION
-------------------------------------------------------
Knowing the frame moved 154 px means the window can be moved 154 px to match. So a
recompose does not have to be thrown away: the crop is offset by the measured shift and
the comparison is like for like again. That is why this tool compares far more pairs than
`burst_detect.py` could.

IT CHECKS ITS OWN ALIGNMENT, because a registration that silently fails would produce
exactly the confident nonsense the first version produced. After offsetting, the two
windows are correlated; **if they do not match, no pick is made.** A tool that cannot
fail is worse than no tool, and this project has already paid for that lesson once with a
face detector that reported a clean bill of health because its data had gone missing.

WHAT IT MEASURES
----------------
`acuity_p10` from qc.py, unchanged: the 10th percentile of the 10-90% edge rise distance,
lower being sharper, measured at 1:1 on the window around the camera's own focus point -
Canon's AFAreaXPositions, Sony's FocusLocation. Never on a downsized preview, where a
one-pixel focus difference falls below the floor.

Ties are reported, not broken. On a genuine repeat where both frames came out fine the
difference is often 4%, which is nothing, and round 4 measured how badly this project
reads meaning into small differences.

Usage:
  python harness/pick_best.py --survey out/survey/af_survey.tsv \\
      --out out/survey/picks.json --sheets out/survey/picks
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
from collections import Counter

import cv2
import numpy as np
from PIL import Image, ImageDraw

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "harness"))
import qc                                                       # noqa: E402
from focus_rank import COLS, _parse_dt, _camera, focus_point    # noqa: E402

Image.MAX_IMAGE_PIXELS = None
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from config import EXIFTOOL          # $EXIFTOOL, else "exiftool" on PATH
PC_W = 512        # phase correlation runs at this width
WINDOW = 768      # the measured window, in original pixels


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
            try:
                r["full_w"] = int(r["ImageWidth"])
                r["full_h"] = int(r["ImageHeight"])
            except ValueError:
                r["full_w"] = r["full_h"] = 0
            if r["dt"] and r["fp"] and r["full_w"]:
                rows.append(r)
    rows.sort(key=lambda r: (r["cam"], r["dt"]))
    return rows


def pc_image(jpg):
    im = cv2.imread(jpg, cv2.IMREAD_GRAYSCALE)
    if im is None:
        return None
    h = max(1, int(PC_W * im.shape[0] / im.shape[1]))
    im = cv2.resize(im, (PC_W, h))
    win = np.outer(np.hanning(h), np.hanning(PC_W))
    return np.float32(im) * win


def shift_between(a, b):
    """(dx, dy) in PC_W-space and the confidence, or None."""
    if a is None or b is None:
        return None
    (dx, dy), conf = cv2.phaseCorrelate(a, b)
    return dx, dy, float(conf)


def groups_of(rows, pv, conf_min, max_shift_pct, gap, max_cum_pct):
    """Runs of consecutive frames that are the same shot, with each frame's offset.

    The offset accumulates from the first frame of the run, and the run is cut when the
    accumulated offset grows past `max_cum_pct`: three 1% steps in one direction is a
    slow pan, not three goes at one picture.
    """
    out, cur, cum = [], [], []
    prev_img = None
    for r in rows:
        img = pc_image(os.path.join(pv, r["stem"] + ".jpg"))
        if not cur:
            cur, cum, prev_img = [r], [(0.0, 0.0)], img
            continue
        prev = cur[-1]
        dt = (r["dt"] - prev["dt"]).total_seconds()
        s = shift_between(prev_img, img) if r["cam"] == prev["cam"] else None
        ok = False
        if s and dt <= gap:
            dx, dy, conf = s
            step = (dx * dx + dy * dy) ** 0.5 / PC_W * 100.0
            nx, ny = cum[-1][0] + dx, cum[-1][1] + dy
            tot = (nx * nx + ny * ny) ** 0.5 / PC_W * 100.0
            if conf >= conf_min and step <= max_shift_pct and tot <= max_cum_pct:
                cur.append(r)
                cum.append((nx, ny))
                ok = True
        if not ok:
            if len(cur) > 1:
                out.append(list(zip(cur, cum)))
            cur, cum = [r], [(0.0, 0.0)]
        prev_img = img
    if len(cur) > 1:
        out.append(list(zip(cur, cum)))
    return out


def extract_full(paths, work):
    os.makedirs(work, exist_ok=True)
    todo = [p for p in paths
            if not os.path.exists(os.path.join(work,
                                               os.path.splitext(os.path.basename(p))[0] + ".jpg"))]
    if not todo:
        return
    fd, lst = tempfile.mkstemp(suffix=".txt", text=True)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write("\n".join(todo))
    try:
        subprocess.run([EXIFTOOL, "-b", "-JpgFromRaw", "-w!",
                        os.path.join(work, "%f.jpg"), "-@", lst],
                       stdin=subprocess.DEVNULL, capture_output=True)
    finally:
        os.unlink(lst)


def crop_at(jpg, cx, cy, win=WINDOW):
    try:
        im = Image.open(jpg)
    except Exception:                                          # noqa: BLE001
        return None
    l = max(0, min(im.size[0] - win, int(cx) - win // 2))
    t = max(0, min(im.size[1] - win, int(cy) - win // 2))
    return im.crop((l, t, l + win, t + win)).convert("RGB")


def norm(a):
    a = np.asarray(a.convert("L"), dtype=np.float32)
    a -= a.mean()
    s = a.std()
    return None if s < 1e-3 else a / s


def process(grp, work, align_min, tie):
    """Measure one run. The anchor is the first frame's focus point."""
    anchor, _ = grp[0]
    scale = anchor["full_w"] / float(PC_W)
    ax, ay = anchor["fp"]
    res, crops = [], []
    for r, (dx, dy) in grp:
        jpg = os.path.join(work, r["stem"] + ".jpg")
        c = crop_at(jpg, ax + dx * scale, ay + dy * scale)
        if c is None:
            res.append({"stem": r["stem"], "acuity": None, "note": "no_jpeg",
                        "offset_px": [round(dx * scale), round(dy * scale)]})
            crops.append(None)
            continue
        rgb = np.asarray(c)
        m = qc.edge_metrics(qc.luma(rgb), rgb, n_edges=1200, half=6.0)
        a = m.get("acuity_p10")
        res.append({"stem": r["stem"],
                    # Absolute path, so the Lightroom side can match on it rather than
                    # on the filename. Canon's counter wraps at 9999 and trips from
                    # different years DO collide by stem; matching on a stem can then
                    # relabel a published photo from another batch.
                    "path": os.path.abspath(r["path"]).replace("/", "\\"),
                    "acuity": None if a != a else round(float(a), 4),
                    "n_edges": int(m.get("n_edges") or 0),
                    "offset_px": [round(dx * scale), round(dy * scale)],
                    "note": None if a == a else "too_few_edges"})
        crops.append(c)

    # Did the alignment actually land? If not, nothing is comparable.
    base = norm(crops[0]) if crops[0] is not None else None
    for i, c in enumerate(crops):
        if i == 0 or base is None or c is None:
            res[i]["aligned"] = 1.0 if i == 0 else None
            continue
        n = norm(c)
        res[i]["aligned"] = None if n is None else round(float((base * n).mean()), 3)

    ok = [d for d in res
          if d["acuity"] is not None and (d["aligned"] is not None and d["aligned"] >= align_min)]
    rec = {"frames": [d["stem"] for d in res], "n": len(res), "detail": res,
           "winner": None, "tied": [], "flag": None}
    if len(ok) < 2:
        rec["flag"] = "alignment_failed" if any(
            d["aligned"] is not None and d["aligned"] < align_min for d in res) else "not_measurable"
        return rec, crops
    ok.sort(key=lambda d: d["acuity"])
    rec["winner"] = ok[0]["stem"]
    rec["tied"] = [d["stem"] for d in ok[1:] if d["acuity"] - ok[0]["acuity"] <= tie]
    rec["spread"] = round(ok[-1]["acuity"] - ok[0]["acuity"], 4)
    if rec["tied"]:
        rec["flag"] = "tie"
    return rec, crops


def sheet(grp, rec, crops, out_dir, cell=400):
    os.makedirs(out_dir, exist_ok=True)
    n = len(crops)
    sh = Image.new("RGB", (cell * n, cell + 38), (18, 18, 20))
    d = ImageDraw.Draw(sh)
    for i, ((r, _), c) in enumerate(zip(grp, crops)):
        x = i * cell
        if c is not None:
            sh.paste(c.resize((cell, cell), Image.LANCZOS), (x, 0))
        det = rec["detail"][i]
        mark = ("PICK" if det["stem"] == rec["winner"]
                else "tie" if det["stem"] in rec["tied"] else "")
        col = ((120, 230, 140) if mark == "PICK" else
               (235, 205, 120) if mark == "tie" else (185, 185, 185))
        sc = "%.3f" % det["acuity"] if det["acuity"] is not None else (det["note"] or "-")
        al = "" if det["aligned"] is None else " align %.2f" % det["aligned"]
        off = det["offset_px"]
        d.text((x + 8, cell + 6), "%s  rise %s %s" % (det["stem"], sc, mark), fill=col)
        d.text((x + 8, cell + 21), "offset %+d,%+d px%s" % (off[0], off[1], al),
               fill=(150, 150, 150))
        if mark == "PICK":
            d.rectangle([x + 1, 1, x + cell - 2, cell - 2], outline=(120, 230, 140), width=3)
    name = "%s_n%d_%s.png" % (grp[0][0]["dt"].strftime("%m%d_%H%M%S"), len(grp),
                              grp[0][0]["stem"])
    sh.save(os.path.join(out_dir, name))
    return name


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--survey", required=True)
    ap.add_argument("--src", required=True,
                    help="folder of originals to read (never written to)")
    ap.add_argument("--pv", default=os.path.join(os.environ.get("TEMP", "/tmp"),
                                                 "burst_detect_pv"))
    ap.add_argument("--work", default=os.path.join(os.environ.get("TEMP", "/tmp"),
                                                   "pick_best_full"))
    ap.add_argument("--out", required=True)
    ap.add_argument("--sheets")
    ap.add_argument("--conf", type=float, default=0.30, help="min phase-correlation confidence")
    ap.add_argument("--max-shift", type=float, default=3.0, help="max step, %% of frame width")
    ap.add_argument("--max-cum", type=float, default=4.0, help="max total drift across a run")
    ap.add_argument("--gap", type=float, default=20.0, help="max seconds between frames")
    ap.add_argument("--align", type=float, default=0.45,
                    help="aligned windows must correlate at least this much to be compared")
    ap.add_argument("--tie", type=float, default=0.05)
    ap.add_argument("--sample", type=int, default=0)
    ap.add_argument("--keep-jpeg", action="store_true", help="do not delete extracted JPEGs")
    args = ap.parse_args()

    rows = load(args.survey, args.src)
    print("%d frames with a focus point; finding repeat runs..." % len(rows))
    grps = groups_of(rows, args.pv, args.conf, args.max_shift, args.gap, args.max_cum)
    sizes = Counter(len(g) for g in grps)
    print("%d runs of 2 or more: %s"
          % (len(grps), ", ".join("%d*%d" % (v, k) for k, v in sorted(sizes.items()))))
    print("%d frames inside them" % sum(len(g) for g in grps))
    if args.sample:
        grps = grps[:args.sample]
        print("measuring the first %d (--sample)" % len(grps))

    paths = [r["path"] for g in grps for r, _ in g]
    print("extracting %d full-size JPEGs (one exiftool process)..." % len(paths))
    extract_full(paths, args.work)

    out = []
    for i, g in enumerate(grps, 1):
        rec, crops = process(g, args.work, args.align, args.tie)
        if args.sheets:
            rec["sheet"] = sheet(g, rec, crops, args.sheets)
        out.append(rec)
        if i % 50 == 0:
            print("   %d/%d" % (i, len(grps)), flush=True)

    picks = [r for r in out if r["winner"]]
    flags = Counter(r["flag"] for r in out if r["flag"])
    print("\n%d runs, %d with a pick" % (len(out), len(picks)))
    print("%d frames would collapse to %d" % (sum(r["n"] for r in picks), len(picks)))
    if flags:
        print("flags: " + ", ".join("%s=%d" % kv for kv in flags.most_common()))
    clear = [r for r in picks if not r["tied"]]
    print("%d runs have a clear winner, %d are a tie" % (len(clear), len(picks) - len(clear)))

    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as fh:
        json.dump({"conf": args.conf, "max_shift": args.max_shift,
                   "align": args.align, "tie": args.tie, "runs": out}, fh, indent=1)
    print("\nwrote %s" % args.out)
    if args.sheets:
        print("proof sheets in %s" % args.sheets)
    if not args.keep_jpeg:
        print("(full JPEGs cached in %s; delete it to reclaim the space)" % args.work)


if __name__ == "__main__":
    main()
