# -*- coding: utf-8 -*-
"""Find legible text in submission candidates.

Adobe refuses content with visible watermarks, branding or logos, and separately
refuses content containing the names of government agencies. Both of those are
text problems, so this scans each file for readable words and reports them with
their location in the full-resolution frame, so they can be cloned out or the
file dropped.

Runs tesseract over overlapping tiles at half resolution, which is roughly the
scale at which a buyer would still read a sign.

Usage: python ocr_scan.py <image> [<image> ...]
"""
import json
import os
import subprocess
import sys
import tempfile

from PIL import Image

Image.MAX_IMAGE_PIXELS = None

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from config import TESSERACT         # $TESSERACT, else "tesseract" on PATH
SCALE = 0.5
TILE = 1500
OVERLAP = 250
MIN_CONF = 62
MIN_LEN = 3

# tesseract happily hallucinates punctuation soup out of brickwork
IGNORE = {"the", "and", "for", "***", "---"}


def scan(path: str):
    im = Image.open(path).convert("RGB")
    W, H = im.size
    sm = im.resize((int(W * SCALE), int(H * SCALE)), Image.LANCZOS)
    w, h = sm.size
    found = []
    step = TILE - OVERLAP
    with tempfile.TemporaryDirectory() as td:
        for y0 in range(0, max(1, h - OVERLAP), step):
            for x0 in range(0, max(1, w - OVERLAP), step):
                x1, y1 = min(x0 + TILE, w), min(y0 + TILE, h)
                if x1 - x0 < 60 or y1 - y0 < 60:
                    continue
                tp = os.path.join(td, f"t_{x0}_{y0}.png")
                sm.crop((x0, y0, x1, y1)).save(tp)
                try:
                    raw = subprocess.run(
                        [TESSERACT, tp, "stdout", "--psm", "11", "-c",
                         "tessedit_create_tsv=1", "tsv"],
                        capture_output=True, timeout=180).stdout
                    out = (raw or b"").decode("utf-8", errors="replace")
                except Exception:
                    continue
                for line in out.splitlines()[1:]:
                    p = line.split("\t")
                    if len(p) < 12:
                        continue
                    try:
                        conf = float(p[10])
                    except ValueError:
                        continue
                    txt = p[11].strip()
                    if conf < MIN_CONF or len(txt) < MIN_LEN:
                        continue
                    if not any(c.isalpha() for c in txt) or txt.lower() in IGNORE:
                        continue
                    lx, ly, lw, lh = (int(p[6]), int(p[7]), int(p[8]), int(p[9]))
                    found.append({
                        "text": txt,
                        "conf": round(conf, 1),
                        "height_px": round(lh / SCALE),
                        "xy": [round((x0 + lx) / SCALE), round((y0 + ly) / SCALE)],
                    })
    # merge duplicates from overlapping tiles
    seen, uniq = set(), []
    for f in sorted(found, key=lambda d: -d["height_px"]):
        key = (f["text"].lower(), f["xy"][0] // 300, f["xy"][1] // 300)
        if key in seen:
            continue
        seen.add(key)
        uniq.append(f)
    return uniq


def main():
    args = sys.argv[1:]
    if not args or args[0] in ("-h", "--help"):
        raise SystemExit(
            "usage: python harness/ocr_scan.py [-o OUT.json] <image> [<image> ...]\n"
            "       python harness/ocr_scan.py -o out/batch01/ocr.json folder/*.jpg\n\n"
            "The gate reads out/<OUT>/ocr.json, where <OUT> is the items module's OUT,\n"
            "so pass -o explicitly. Without it the file lands in the current directory.")
    out_path = "ocr.json"
    if args and args[0] in ("-o", "--out"):
        out_path, args = args[1], args[2:]
    d = os.path.dirname(os.path.abspath(out_path))
    if d and not os.path.isdir(d):
        os.makedirs(d, exist_ok=True)
    results = {}
    for path in args:
        name = os.path.basename(path)
        words = scan(path)
        results[name] = words
        big = [w for w in words if w["height_px"] >= 28]
        print(f"\n{name}: {len(words)} words, {len(big)} of them 28px or taller")
        for w in big[:14]:
            print(f"   {w['height_px']:>5}px  conf {w['conf']:>5}  {w['text']!r} at {w['xy']}")
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump(results, fh, indent=1)
    print("\nwrote", out_path)


if __name__ == "__main__":
    main()
