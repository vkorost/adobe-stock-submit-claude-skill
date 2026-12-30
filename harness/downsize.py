# -*- coding: utf-8 -*-
"""Downsize a frame that is soft at 100%.

Softness measured as an edge rise distance in pixels is a property of the
sampling, so halving the linear dimensions roughly halves the rise in pixels
while the scene is unchanged. That makes downsizing a real repair for GLOBAL
softness, and Adobe sanctions it: "Resize your photos accurately",
"Don't enlarge files".

It fixes nothing else. Thin depth of field stays thin, motion blur stays
directional, and no amount of resampling removes a logo. Check `focus_coverage`
before reaching for this, not just `acuity`.

Either give --scale directly, or give --target-acuity and the file's measured
acuity with --from-acuity and let it work out the scale.

The source is never touched. Output is re-encoded once at quality 97 with no
chroma subsampling, ICC kept, EXIF/XMP/IPTC restored.

Usage:
  python downsize.py --src <folder> --out <folder> --file <name.jpg> --scale 0.70
"""
import argparse
import os
import subprocess

from PIL import Image

Image.MAX_IMAGE_PIXELS = None
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from config import EXIFTOOL          # $EXIFTOOL, else "exiftool" on PATH
MP_MIN = 4.0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--file", required=True)
    ap.add_argument("--scale", type=float, default=0.0)
    ap.add_argument("--target-acuity", type=float, default=0.0)
    ap.add_argument("--from-acuity", type=float, default=0.0)
    ap.add_argument("--quality", type=int, default=97)
    args = ap.parse_args()

    scale = args.scale
    if not scale:
        if not (args.target_acuity and args.from_acuity):
            raise SystemExit("give --scale, or both --target-acuity and --from-acuity")
        scale = args.target_acuity / args.from_acuity
    if not 0.2 <= scale < 1.0:
        raise SystemExit(f"scale {scale:.3f} is outside 0.2 to 1.0; "
                         f"enlarging is forbidden and a tiny scale is a mistake")

    sp = os.path.join(args.src, args.file)
    os.makedirs(args.out, exist_ok=True)
    dp = os.path.join(args.out, args.file)

    im = Image.open(sp)
    icc = im.info.get("icc_profile")
    im = im.convert("RGB")
    W, H = im.size
    w, h = int(round(W * scale)), int(round(H * scale))
    mp = w * h / 1e6
    if mp < MP_MIN:
        raise SystemExit(f"{w}x{h} is {mp:.1f} MP, under Adobe's {MP_MIN} MP floor")

    im.resize((w, h), Image.LANCZOS).save(
        dp, "JPEG", quality=args.quality, subsampling=0, optimize=True, icc_profile=icc)
    subprocess.run([EXIFTOOL, "-TagsFromFile", sp, "-EXIF:all", "-XMP:all",
                    "-IPTC:all", "--ICC_Profile:all", "-overwrite_original", "-q", dp],
                   capture_output=True)
    subprocess.run([EXIFTOOL,
                    "-ExifIFD:ColorSpace#=1",
                    "-XMP-photoshop:ICCProfileName=sRGB IEC61966-2.1",
                    "-overwrite_original", "-q", dp], capture_output=True)

    pred = f", predicted acuity {args.from_acuity * scale:.2f} px" if args.from_acuity else ""
    print(f"{args.file}: {W}x{H} -> {w}x{h} at {scale:.0%} "
          f"({mp:.1f} MP, {os.path.getsize(dp)/1e6:.1f} MB){pred}")


if __name__ == "__main__":
    main()
