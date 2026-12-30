# -*- coding: utf-8 -*-
"""Straighten a frame the harness measured as genuinely rotated.

Only run this on a file whose tilt check reported a real rotation, meaning the
horizontal and vertical edge references AGREED. Where they disagree the frame is
not rotated at all, it is converging verticals from an upward camera angle, and
rotating it makes the picture worse. qc.py puts the agreed angle in
`rotation_deg`; this takes that number.

The source is never touched. The straightened copy goes to --out, cropped back to
the original aspect ratio so no empty corner survives, re-encoded once at quality
97 with no chroma subsampling, with the ICC profile kept and EXIF, XMP and IPTC
restored from the original.

Usage:
  python straighten.py --src <folder> --out <folder> --file <name.jpg> --deg <angle>
"""
import argparse
import math
import os
import subprocess

from PIL import Image

Image.MAX_IMAGE_PIXELS = None
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from config import EXIFTOOL          # $EXIFTOOL, else "exiftool" on PATH


def inscribed(W, H, deg):
    """Largest centered rectangle of the ORIGINAL aspect ratio that fits inside
    the frame once it has been rotated by `deg`.

    Keeping the aspect ratio matters more than squeezing out the last few pixels:
    a stock frame that quietly changes shape is harder to reason about than one
    that loses one percent of its width.
    """
    a = abs(math.radians(deg))
    c, s = math.cos(a), math.sin(a)
    r = W / float(H)
    w = min(W / (c + s / r), H / (s + c / r) * r)
    return int(round(w)), int(round(w / r))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--file", required=True)
    ap.add_argument("--deg", type=float, required=True,
                    help="rotation the harness measured; the image is turned back by this")
    ap.add_argument("--quality", type=int, default=97)
    args = ap.parse_args()

    sp = os.path.join(args.src, args.file)
    os.makedirs(args.out, exist_ok=True)
    dp = os.path.join(args.out, args.file)

    im = Image.open(sp)
    icc = im.info.get("icc_profile")
    im = im.convert("RGB")
    W, H = im.size

    # Pillow rotates counter-clockwise for a positive angle, and the harness
    # reports the angle the frame IS rotated by, so turn it back by the same sign.
    rot = im.rotate(args.deg, resample=Image.BICUBIC, expand=False,
                    fillcolor=(0, 0, 0))
    cw, ch = inscribed(W, H, args.deg)
    left, top = (W - cw) // 2, (H - ch) // 2
    out = rot.crop((left, top, left + cw, top + ch))

    out.save(dp, "JPEG", quality=args.quality, subsampling=0, optimize=True,
             icc_profile=icc)
    subprocess.run([EXIFTOOL, "-TagsFromFile", sp, "-EXIF:all", "-XMP:all",
                    "-IPTC:all", "--ICC_Profile:all", "-overwrite_original", "-q", dp],
                   capture_output=True)
    subprocess.run([EXIFTOOL,
                    "-ExifIFD:ColorSpace#=1",
                    "-XMP-photoshop:ICCProfileName=sRGB IEC61966-2.1",
                    "-overwrite_original", "-q", dp], capture_output=True)

    mp = cw * ch / 1e6
    print(f"{args.file}: rotated {args.deg:+.2f} deg, "
          f"{W}x{H} -> {cw}x{ch} ({mp:.1f} MP, {100*cw/W:.1f}% of width kept), "
          f"{os.path.getsize(dp)/1e6:.1f} MB")


if __name__ == "__main__":
    main()
