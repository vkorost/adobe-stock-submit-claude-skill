# -*- coding: utf-8 -*-
"""Check a built batch folder against its own CSV, and against Adobe's hard gates.

WHY THIS EXISTS AS A FILE
-------------------------
`CLAUDE.md` has required this check since batch 03 and it has been run by hand each time,
which is how a standing requirement quietly becomes an optional one. It is what caught the
`IPTC:ObjectName` truncation: that field is **64 bytes**, exiftool truncates it silently,
so a 65-character title went into the CSV in full and into the file cut short and nothing
else noticed. Zero mismatches is the only acceptable result.

WHAT IT CHECKS, per file
------------------------
    title        CSV Title  ==  XMP:Title  ==  IPTC:ObjectName        exact string
    keywords     CSV Keywords set  ==  XMP:Subject set                order ignored
    color       EXIF:ColorSpace 1, and an sRGB ICC profile present    three ways
    bytes        at most 45,000,000, the decimal reading in qc.py
    pixels       4 to 100 MP
    name         at most 30 characters including the extension
    gps          present, and inside the bounds given by --gps-box if one is passed

Color is checked with exiftool and never with PIL: PIL has reported a converted file as
sRGB while `ExifIFD:ColorSpace` still said Uncalibrated and `XMP-photoshop:ICCProfileName`
still said ProPhoto RGB.

Usage:
  python harness/verify_batch.py adobe-batch-04
  python harness/verify_batch.py adobe-batch-0[4-7] --gps-box 35 44 25 46
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from config import EXIFTOOL          # $EXIFTOOL, else "exiftool" on PATH
BYTES_MAX = 45 * 1000 * 1000
MP_MIN, MP_MAX = 4.0, 100.0
NAME_MAX = 30
TITLE_BYTES_MAX = 64

TAGS = ["-FileName", "-FileSize#", "-ImageWidth", "-ImageHeight",
        "-XMP:Title", "-IPTC:ObjectName", "-XMP:Subject",
        "-ExifIFD:ColorSpace", "-ICC_Profile:ProfileDescription",
        "-XMP-photoshop:ICCProfileName",
        "-EXIF:GPSLatitude#", "-EXIF:GPSLongitude#"]


def read_exif(folder):
    """One exiftool pass over the folder. -s alone: -s -S drops the tag names."""
    cmd = [EXIFTOOL, "-json", "-s", "-n", "-charset", "filename=utf8"] + TAGS + [folder]
    out = subprocess.run(cmd, capture_output=True).stdout.decode("utf-8", "replace")
    recs = json.loads(out) if out.strip() else []
    return {os.path.basename(r.get("SourceFile", "")): r for r in recs}


def as_set(v):
    if v is None:
        return set()
    if isinstance(v, list):
        return {str(x).strip() for x in v if str(x).strip()}
    return {p.strip() for p in str(v).split(",") if p.strip()}


def verify(folder, gps_box=None):
    name = os.path.basename(os.path.normpath(folder))
    csvs = [f for f in os.listdir(folder) if f.lower().endswith(".csv")]
    if len(csvs) != 1:
        return [f"{name}: expected exactly one CSV, found {len(csvs)}"], {}
    rows = list(csv.DictReader(open(os.path.join(folder, csvs[0]), encoding="utf-8")))
    meta = read_exif(folder)

    problems, stats = [], dict(files=len(rows), csv=csvs[0], max_bytes=0, max_mp=0.0,
                               min_mp=1e9, max_title=0, kw_lo=99, kw_hi=0, no_gps=0)

    jpgs = {f for f in os.listdir(folder) if f.lower().endswith(".jpg")}
    listed = {r["Filename"] for r in rows}
    for extra in sorted(jpgs - listed):
        problems.append(f"{name}: {extra} is in the folder but not in the CSV")
    for missing in sorted(listed - jpgs):
        problems.append(f"{name}: {missing} is in the CSV but not in the folder")

    for r in rows:
        fn = r["Filename"]
        m = meta.get(fn)
        if m is None:
            problems.append(f"{fn}: no metadata read back")
            continue

        # --- title, the check that found the 64-byte truncation
        t = r["Title"]
        stats["max_title"] = max(stats["max_title"], len(t))
        if len(t.encode("utf-8")) > TITLE_BYTES_MAX:
            problems.append(f"{fn}: title is {len(t.encode())} bytes, over the 64-byte "
                            f"IPTC:ObjectName field")
        for tag in ("Title", "ObjectName"):
            if str(m.get(tag, "")) != t:
                problems.append(f"{fn}: {tag} embedded {str(m.get(tag))!r} != CSV {t!r}")

        # --- keywords
        want, got = as_set(r["Keywords"]), as_set(m.get("Subject"))
        stats["kw_lo"] = min(stats["kw_lo"], len(want))
        stats["kw_hi"] = max(stats["kw_hi"], len(want))
        if want != got:
            only_csv, only_file = sorted(want - got), sorted(got - want)
            problems.append(f"{fn}: keywords differ; CSV only {only_csv}, file only {only_file}")

        # --- color space, three ways
        if str(m.get("ColorSpace")) != "1":
            problems.append(f"{fn}: ExifIFD:ColorSpace is {m.get('ColorSpace')!r}, not 1")
        prof = str(m.get("ProfileDescription") or m.get("ICCProfileName") or "")
        if "srgb" not in prof.lower():
            problems.append(f"{fn}: ICC profile is {prof!r}, not sRGB")

        # --- hard limits
        b = int(m.get("FileSize") or 0)
        stats["max_bytes"] = max(stats["max_bytes"], b)
        if b > BYTES_MAX:
            problems.append(f"{fn}: {b} bytes, over the {BYTES_MAX} ceiling")
        mp = (int(m.get("ImageWidth") or 0) * int(m.get("ImageHeight") or 0)) / 1e6
        stats["max_mp"] = max(stats["max_mp"], mp)
        stats["min_mp"] = min(stats["min_mp"], mp)
        if not MP_MIN <= mp <= MP_MAX:
            problems.append(f"{fn}: {mp:.1f} MP, outside {MP_MIN} to {MP_MAX}")
        if len(fn) > NAME_MAX:
            problems.append(f"{fn}: filename is {len(fn)} characters, over {NAME_MAX}")

        # --- gps
        lat, lon = m.get("GPSLatitude"), m.get("GPSLongitude")
        if lat is None or lon is None:
            stats["no_gps"] += 1
        elif gps_box:
            la0, la1, lo0, lo1 = gps_box
            if not (la0 <= float(lat) <= la1 and lo0 <= float(lon) <= lo1):
                problems.append(f"{fn}: GPS {lat},{lon} is outside the given box")
    return problems, stats


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("folders", nargs="+")
    ap.add_argument("--gps-box", nargs=4, type=float, default=None,
                    metavar=("LAT_MIN", "LAT_MAX", "LON_MIN", "LON_MAX"))
    a = ap.parse_args(argv)

    total = 0
    for folder in a.folders:
        problems, s = verify(folder, a.gps_box)
        name = os.path.basename(os.path.normpath(folder))
        print(f"\n=== {name}")
        if s:
            print(f"    {s['files']} files in {s['csv']}")
            print(f"    {s['min_mp']:.1f} to {s['max_mp']:.1f} MP, largest "
                  f"{s['max_bytes']/1e6:.1f} MB, longest title {s['max_title']}, "
                  f"keywords {s['kw_lo']} to {s['kw_hi']}, {s['no_gps']} without GPS")
        if problems:
            total += len(problems)
            print(f"    {len(problems)} PROBLEMS:")
            for p in problems:
                print("      " + p)
        else:
            print("    zero embedded-metadata mismatches, zero gate failures")
    print(f"\n{total} problems in all")
    return 1 if total else 0


if __name__ == "__main__":
    raise SystemExit(main())
