# -*- coding: utf-8 -*-
"""Find the frames that contain an IDENTIFIABLE person, measured rather than guessed.

WHY THIS IS ALLOWED, GIVEN THE STANDING RULE AGAINST FACE DETECTION
-------------------------------------------------------------------
`CLAUDE.md` says: *"No automated face or people detection. Haar cascades fire constantly
on weathered stone, which is most of this archive: nine false faces on one wall at Su
Tempiesu, fourteen on a single statue, and the only true detection was a sculpted head."*
That ruling ends with its own exit: *"Reviving it needs YuNet or YOLO, not a cascade."*
This is that revival, with YuNet, and it inherits the obligation that killed the first
attempt: **a detector that cannot fail is worse than no detector**, so every detection
this makes is written out as a crop to be looked at.

Expect carved faces. Most of this archive is sculpture, reliefs and funerary stelae, and
a detector trained on human faces will find the human faces carved into them. That is not
a bug to be suppressed with a higher threshold; it is a thing to be read off the sheets
and excluded by subject, because a sculpted head needs no model release.

WHAT IT DECIDES, AND ON WHAT EVIDENCE
--------------------------------------
Adobe's release page: no release is needed for *"Crowds where individual people aren't
identifiable."* The project then measured where that line actually falls, on files with
known verdicts:

    distant beach crowd      faces 12 to 20 px     ACCEPTED, no release
    palace gate crowd       faces 90 to 130 px    REFUSED on IP
    pier crowd     faces 80 to 110 px    held before submission

So the test is face height in ORIGINAL pixels, and the thresholds below come from those
verdicts rather than from taste. A downsize cannot rescue a large face either: a 50 MP
frame hits Adobe's 4 MP floor at scale 0.28, which only takes a 110 px face to 31 px.

    >= 90 px    identifiable. His call, and the measured precedent is a refusal.
    20 to 90    borderline. Put it in front of the owner with the number on it.
    <= 20 px    the distant-crowd case. No release needed, not a problem.

WHY THE PREVIEW IS THE RIGHT PLACE TO LOOK
-------------------------------------------
Detection runs on the 1620x1080 embedded preview, which is scale 0.198 of the 8192 px
original. A 90 px face is therefore about 18 px in the preview, right at the bottom of
what the detector can see - and that is a feature, not a limitation. **The detector's own
floor sits almost exactly on the decision threshold**, so the faces it misses are the
ones the measured evidence says do not matter.

WHAT IT CANNOT DO
-----------------
It finds faces, not people, and it has no idea whose face it found. "Is this my family"
is a different question and Lightroom already holds the answer, because they are named there
in People view; a plugin reading person keywords answers it exactly. Use both: this one
finds strangers in frame and measures them, that one finds known people by name.

Usage:
  python harness/people_scan.py --survey out/survey/af_survey.tsv \\
      --model models/yunet/face_detection_yunet_2023mar.onnx \\
      --out out/survey/people.json --sheets out/survey/faces
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from collections import Counter

import cv2
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "harness"))
from focus_rank import COLS, _parse_dt, _camera  # noqa: E402

BIG = 90.0        # identifiable, in ORIGINAL pixels. the palace-gate case was refused at 90 to 130.
SMALL = 20.0      # the small-face ceiling: accepted with no release at 12 to 20.


def load(survey, src):
    rows = []
    with open(survey, encoding="utf-8", errors="replace") as fh:
        for line in fh:
            p = line.rstrip("\n").split("\t")
            if len(p) < len(COLS):
                p += ["-"] * (len(COLS) - len(p))
            r = dict(zip(COLS, p))
            r["stem"] = os.path.splitext(r["FileName"])[0]
            r["path"] = os.path.join(src, r["Directory"], r["FileName"])
            r["dt"] = _parse_dt(r)
            r["cam"] = _camera(r)
            try:
                r["full_w"] = int(r["ImageWidth"])
            except ValueError:
                r["full_w"] = 0
            rows.append(r)
    return rows


def scan_one(det, jpg, full_w, score):
    """Faces in one preview, sized back to original pixels."""
    im = cv2.imread(jpg, cv2.IMREAD_COLOR)
    if im is None:
        return None, None
    h, w = im.shape[:2]
    det.setInputSize((w, h))
    det.setScoreThreshold(score)
    _, faces = det.detect(im)
    scale = (full_w / float(w)) if full_w else 1.0
    out = []
    if faces is not None:
        for f in faces:
            x, y, fw, fh = (float(v) for v in f[:4])
            out.append({
                "box_pv": [int(x), int(y), int(fw), int(fh)],
                "h_orig": round(fh * scale, 1),
                "frac_h": round(fh / float(h), 4),
                "score": round(float(f[-1]), 3),
            })
    out.sort(key=lambda d: -d["h_orig"])
    return out, im


def classify(faces):
    if not faces:
        return "none"
    big = faces[0]["h_orig"]
    if big >= BIG:
        return "identifiable"
    if big >= SMALL:
        return "borderline"
    return "crowd_ok"


def sheets(hits, work, out_dir, per_sheet=40, cell=150):
    """Every detection, cropped and tiled, because this detector must be checkable.

    The first face scanner in this project reported zero faces on every file for a while
    and looked like good news; it had silently lost its cascade data. Anything that can
    degrade to a clean bill of health has to show its work.
    """
    from PIL import Image, ImageDraw
    os.makedirs(out_dir, exist_ok=True)
    crops = []
    for stem, jpg, faces in hits:
        im = cv2.imread(jpg, cv2.IMREAD_COLOR)
        if im is None:
            continue
        H, W = im.shape[:2]
        for f in faces:
            x, y, w, h = f["box_pv"]
            pad = int(max(w, h) * 0.6)
            x0, y0 = max(0, x - pad), max(0, y - pad)
            x1, y1 = min(W, x + w + pad), min(H, y + h + pad)
            if x1 - x0 < 8 or y1 - y0 < 8:
                continue
            c = cv2.cvtColor(im[y0:y1, x0:x1], cv2.COLOR_BGR2RGB)
            crops.append((stem, f, Image.fromarray(c)))
    crops.sort(key=lambda t: -t[1]["h_orig"])
    cols = 8
    for s in range(0, len(crops), per_sheet):
        chunk = crops[s:s + per_sheet]
        rows_n = (len(chunk) + cols - 1) // cols
        sh = Image.new("RGB", (cols * cell, rows_n * (cell + 26) + 18), (18, 18, 20))
        d = ImageDraw.Draw(sh)
        d.text((6, 3), "detections %d-%d of %d, largest first - ARE THESE PEOPLE?"
               % (s + 1, s + len(chunk), len(crops)), fill=(210, 210, 210))
        for i, (stem, f, img) in enumerate(chunk):
            img = img.resize((cell - 4, cell - 4), Image.LANCZOS)
            x, y = (i % cols) * cell, 18 + (i // cols) * (cell + 26)
            sh.paste(img, (x + 2, y + 2))
            col = ((235, 120, 120) if f["h_orig"] >= BIG else
                   (235, 205, 120) if f["h_orig"] >= SMALL else (150, 200, 150))
            d.text((x + 4, y + cell - 1), stem, fill=(165, 165, 165))
            d.text((x + 4, y + cell + 11), "%.0f px  p=%.2f" % (f["h_orig"], f["score"]),
                   fill=col)
        sh.save(os.path.join(out_dir, "faces_%03d.png" % (s // per_sheet)))
    return len(crops)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--survey", required=True)
    ap.add_argument("--src", required=True,
                    help="folder of originals to read (never written to)")
    ap.add_argument("--model", default=os.path.join(ROOT, "models", "yunet",
                                                    "face_detection_yunet_2023mar.onnx"))
    ap.add_argument("--work", default=os.path.join(os.environ.get("TEMP", "/tmp"),
                                                   "burst_detect_pv"),
                    help="preview cache written by burst_detect.py / scene_group.py")
    ap.add_argument("--out", required=True)
    ap.add_argument("--sheets", help="write detection crops here. LOOK AT THEM.")
    ap.add_argument("--score", type=float, default=0.75,
                    help="YuNet confidence. Lower finds more carved faces, not fewer.")
    ap.add_argument("--limit", type=int, default=0, help="first N frames only")
    args = ap.parse_args()

    if not os.path.exists(args.model):
        sys.exit("model not found: %s" % args.model)
    det = cv2.FaceDetectorYN.create(args.model, "", (320, 320))

    rows = load(args.survey, args.src)
    if args.limit:
        rows = rows[:args.limit]

    results, hits, miss = {}, [], 0
    for i, r in enumerate(rows, 1):
        jpg = os.path.join(args.work, r["stem"] + ".jpg")
        if not os.path.exists(jpg):
            miss += 1
            continue
        faces, _ = scan_one(det, jpg, r["full_w"], args.score)
        if faces is None:
            miss += 1
            continue
        results[r["stem"]] = {"faces": faces, "verdict": classify(faces),
                              "dir": r["Directory"]}
        if faces:
            hits.append((r["stem"], jpg, faces))
        if i % 500 == 0:
            print("   %d/%d" % (i, len(rows)), flush=True)

    tally = Counter(v["verdict"] for v in results.values())
    print("\n%d frames scanned, %d previews missing" % (len(results), miss))
    print("\n%-14s %6s   %s" % ("verdict", "frames", "meaning"))
    for k, meaning in (("identifiable", "a face >= %.0f px. the palace-gate case was refused at this size." % BIG),
                       ("borderline", "%.0f to %.0f px. Needs the owner's eye." % (SMALL, BIG)),
                       ("crowd_ok", "<= %.0f px. The the small-face case case, no release needed." % SMALL),
                       ("none", "no face found")):
        print("   %-12s %6d   %s" % (k, tally.get(k, 0), meaning))
    print("\n%d frames carry at least one detection, %d detections in all"
          % (len(hits), sum(len(f) for _, _, f in hits)))

    if args.sheets:
        n = sheets(hits, args.work, args.sheets)
        print("\n%d crops written to %s" % (n, args.sheets))
        print("LOOK AT THESE. Most of this archive is carved stone and the detector will")
        print("find the faces carved into it. A sculpted head needs no release.")

    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as fh:
        json.dump({"big_px": BIG, "small_px": SMALL, "score": args.score,
                   "frames": results}, fh, indent=1)
    print("\nwrote %s" % args.out)


if __name__ == "__main__":
    main()
