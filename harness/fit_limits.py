# -*- coding: utf-8 -*-
"""Resize a frame until it actually fits Adobe's ceilings, by measuring, not predicting.

WHY A SEARCH AND NOT A FORMULA
------------------------------
Encoded JPEG size is not a clean function of pixel count. A 191.9 MP panorama at 134.7 MB
does not land at 45 MB simply by scaling to sqrt(45/134.7): detail per pixel rises as you
downsample, so bytes fall more slowly than area. Predicting it and shipping the prediction
is how this project has made its worst mistakes. So this encodes the candidate, reads the
file size back off disk, and iterates until the real number fits.

THE CEILINGS, from `references/acceptance-rules.md`
---------------------------------------------------
    megapixels   4 MP floor, 100 MP ceiling
    bytes        45,000,000 (qc.py's `bytes_max`, decimal MB, the strict reading)

A margin is applied to both so a later metadata write cannot push a file back over. The
GPS pass adds about 6 KB, and an embedded title and keyword set adds a little more.

WHAT IT TRADES AWAY, AND IN WHICH ORDER
---------------------------------------
**Pixels before quality.** Moderators inspect at 100 to 200%, so compression artifacts are
the expensive currency and resolution is the cheap one: a 50 MP frame has far more pixels
than any buyer needs, while a visible JPEG artifact at 200% is a quality refusal. So the
search drops scale first, at a fixed high quality, and only lowers quality as a last
resort before giving up.

**Do not expect downsizing to fix noise.** That is the intuitive claim and it did not
survive measurement on 2026-11-17. Sweeping three genuinely grainy frames (ISO 1600, 2500
and 5000) from full size down to the 4 MP floor moved the measured sigma by almost
nothing, and often *upward*: a frame read 3.55 at full size and 3.74, 4.38, 4.29, 3.90
at successive steps down. The direction also depends on the resampler, which settles it:
at scale 0.7 the same frame measures 4.38 under Lanczos, 4.94 under a box filter and 2.52
under bilinear. A quantity that triples depending on which resampling kernel is used is
not measuring the file, so it cannot answer "would a downsize rescue this".

The textbook argument, that averaging four pixels halves the noise, assumes independent
per-pixel noise. In an already-demosaiced, noise-reduced, JPEG-quantised frame the grain
is correlated across neighbouring pixels, so that assumption does not hold.

So this tool resizes to meet Adobe's **size** ceilings and makes no claim about grain. A
noisy frame is a decision for the contributor, not a repair.

Usage:
  python harness/fit_limits.py --src BATCH_FOLDER --out out/analysis/fitted FILE [FILE ...]
  python harness/fit_limits.py --src ... --out ... --all-over-limit --qc out/analysis/qc/qc.csv
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess

from PIL import Image

Image.MAX_IMAGE_PIXELS = None

import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from config import EXIFTOOL          # $EXIFTOOL, else "exiftool" on PATH
MP_MIN = 4.0
MP_MAX = 100.0
BYTES_MAX = 45 * 1000 * 1000

MP_MARGIN = 0.97        # aim at 97 MP, not 100
BYTES_MARGIN = 0.96     # aim at 43.2 MB, not 45
QUALITY_START = 96
QUALITY_FLOOR = 92


def encode(im, path, quality, icc):
    im.save(path, "JPEG", quality=quality, subsampling=0, optimize=True, icc_profile=icc)
    return os.path.getsize(path)


def restore_metadata(src, dst):
    subprocess.run([EXIFTOOL, "-TagsFromFile", src, "-EXIF:all", "-XMP:all",
                    "-IPTC:all", "--ICC_Profile:all", "-overwrite_original", "-q", dst],
                   capture_output=True)
    subprocess.run([EXIFTOOL, "-ExifIFD:ColorSpace#=1",
                    "-XMP-photoshop:ICCProfileName=sRGB IEC61966-2.1",
                    "-overwrite_original", "-q", dst], capture_output=True)


def fit(src_path, dst_path, verbose=True):
    """Return a record describing what it took, or why it could not be done."""
    im0 = Image.open(src_path)
    icc = im0.info.get("icc_profile")
    im0 = im0.convert("RGB")
    W, H = im0.size
    mp0 = W * H / 1e6
    bytes0 = os.path.getsize(src_path)

    # first scale: satisfy the megapixel ceiling
    scale = 1.0
    if mp0 > MP_MAX * MP_MARGIN:
        scale = (MP_MAX * MP_MARGIN / mp0) ** 0.5

    attempts = []
    quality = QUALITY_START
    for _ in range(24):
        w, h = max(1, round(W * scale)), max(1, round(H * scale))
        mp = w * h / 1e6
        if mp < MP_MIN:
            return dict(file=os.path.basename(src_path), ok=False,
                        reason=f"would fall to {mp:.1f} MP, under the {MP_MIN} MP floor",
                        attempts=attempts)
        im = im0 if scale == 1.0 else im0.resize((w, h), Image.LANCZOS)
        nbytes = encode(im, dst_path, quality, icc)
        attempts.append(dict(scale=round(scale, 4), quality=quality,
                             mp=round(mp, 1), mb=round(nbytes / 1e6, 2)))
        if verbose:
            print(f"      try scale {scale:.3f} q{quality}: {mp:6.1f} MP, {nbytes/1e6:6.2f} MB")
        if nbytes <= BYTES_MAX * BYTES_MARGIN and mp <= MP_MAX * MP_MARGIN:
            restore_metadata(src_path, dst_path)
            final = os.path.getsize(dst_path)
            return dict(file=os.path.basename(src_path), ok=True,
                        w=w, h=h, scale=round(scale, 4), quality=quality,
                        mp_before=round(mp0, 1), mp_after=round(mp, 1),
                        mb_before=round(bytes0 / 1e6, 2), mb_after=round(final / 1e6, 2),
                        attempts=attempts)
        # too big: spend pixels first, quality only at the end
        over = nbytes / (BYTES_MAX * BYTES_MARGIN)
        if scale > 0.45:
            scale = scale / (over ** 0.5) * 0.98
        elif quality > QUALITY_FLOOR:
            quality -= 2
        else:
            scale = scale / (over ** 0.5) * 0.98

    return dict(file=os.path.basename(src_path), ok=False,
                reason="search did not converge in 24 attempts", attempts=attempts)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("files", nargs="*")
    ap.add_argument("--qc", default=None,
                    help="qc.csv; with --all-over-limit, fit every file it marks over a ceiling")
    ap.add_argument("--all-over-limit", action="store_true")
    ap.add_argument("--json", default=None)
    a = ap.parse_args(argv)

    files = list(a.files)
    if a.all_over_limit:
        import csv
        for r in csv.DictReader(open(a.qc, encoding="utf-8")):
            fails = r["fails"] or "[]"
            if "file_size" in fails or "resolution" in fails:
                files.append(r["filename"])
    files = sorted(set(files))
    if not files:
        ap.error("no files")

    os.makedirs(a.out, exist_ok=True)
    out = []
    for f in files:
        print(f"{f}:")
        rec = fit(os.path.join(a.src, f), os.path.join(a.out, f))
        out.append(rec)
        if rec["ok"]:
            print(f"   -> {rec['mp_before']} MP / {rec['mb_before']} MB  =>  "
                  f"{rec['w']}x{rec['h']} = {rec['mp_after']} MP / {rec['mb_after']} MB "
                  f"at scale {rec['scale']}, quality {rec['quality']}")
        else:
            print(f"   -> FAILED: {rec['reason']}")
    if a.json:
        json.dump(out, open(a.json, "w", encoding="utf-8"), indent=1)
        print(f"\nwrote {a.json}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
