# -*- coding: utf-8 -*-
"""Embed GPS into JPEGs from a Google Timeline match.

WHERE THE COORDINATES COME FROM
-------------------------------
Not from the camera. The Canon bodies in this archive record no GPS, so the position is
**interpolated from the photographer's own Google Timeline**, matched on capture time by
`timeline_matcher.py` from a companion Lightroom plugin:

    https://github.com/vkorost/lightroom-geotag-timeline-plugin

Two consequences that must stay visible:

* **A timeline point is not a fix on the camera.** It is where the phone was at the
  nearest recorded moment. Report the time gap alongside the coordinate, and never let a
  derived position pass for a measured one.
* **The camera's UTC offset has to be established, not assumed.** Determine it by
  sweeping candidate offsets and scoring each by distance to landmarks of known position.
  **Do not score by the match's own time gap**: on a dense timeline that metric is nearly
  flat across every offset and will happily confirm a wrong one. On one trip the
  time gap read 0.03 to 0.09 h at almost every offset from -8 to +6, while the distance
  test picked +3 h cleanly at 0.87 km against 1.5 to 3.0 km for its neighbours.

WHAT IT WRITES
--------------
`EXIF:GPSLatitude`, `GPSLatitudeRef`, `GPSLongitude`, `GPSLongitudeRef` and the matching
XMP pair, so both readers agree. **Pixels are never touched**: exiftool rewrites metadata
segments only, and the operation is reversible with `exiftool -gps:all= FILE`.

Usage:
  python harness/write_gps.py --geo out/analysis/geo.json --src BATCH_FOLDER
  python harness/write_gps.py --geo out/analysis/geo.json --src BATCH_FOLDER --verify
  python harness/write_gps.py ... --max-dt 0.5     # skip points further than 30 min away
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from config import EXIFTOOL          # $EXIFTOOL, else "exiftool" on PATH


def build_args(geo, src, max_dt):
    """One argfile for one exiftool process. 240 files in a few seconds."""
    lines, written, skipped = [], [], []
    for fn, o in sorted(geo.items()):
        path = os.path.join(src, fn)
        if not os.path.exists(path):
            skipped.append((fn, "not in --src"))
            continue
        if max_dt is not None and abs(o["dt"]) > max_dt:
            skipped.append((fn, f"time gap {o['dt']:.2f} h over --max-dt"))
            continue
        lat, lon = o["lat"], o["lon"]
        lines += [
            f"-EXIF:GPSLatitude={abs(lat)}",
            f"-EXIF:GPSLatitudeRef={'N' if lat >= 0 else 'S'}",
            f"-EXIF:GPSLongitude={abs(lon)}",
            f"-EXIF:GPSLongitudeRef={'E' if lon >= 0 else 'W'}",
            f"-XMP:GPSLatitude={lat}",
            f"-XMP:GPSLongitude={lon}",
            "-overwrite_original",
            "-q",
            path,
            "-execute",
        ]
        written.append(fn)
    return lines, written, skipped


def verify(geo, src, tol_m=15.0):
    """Read the files back and compare to what was asked for. Trust the read, not the write."""
    import math
    files = [os.path.join(src, f) for f in sorted(geo) if os.path.exists(os.path.join(src, f))]
    out = subprocess.run([EXIFTOOL, "-json", "-n", "-GPSLatitude", "-GPSLongitude", *files],
                         capture_output=True, text=True, encoding="utf-8")
    recs = json.loads(out.stdout) if out.stdout.strip() else []
    bad, missing = [], []
    for r in recs:
        fn = os.path.basename(r["SourceFile"])
        if "GPSLatitude" not in r or "GPSLongitude" not in r:
            missing.append(fn)
            continue
        want = geo[fn]
        dlat = (r["GPSLatitude"] - want["lat"]) * 111320.0
        dlon = (r["GPSLongitude"] - want["lon"]) * 111320.0 * math.cos(math.radians(want["lat"]))
        d = math.hypot(dlat, dlon)
        if d > tol_m:
            bad.append((fn, round(d, 1)))
    return len(recs), missing, bad


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--geo", required=True, help="JSON {filename: {lat, lon, dt}}")
    ap.add_argument("--src", required=True)
    ap.add_argument("--max-dt", type=float, default=None,
                    help="skip files whose nearest timeline point is further away than this, in hours")
    ap.add_argument("--verify", action="store_true", help="only read back and compare")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)

    geo = json.load(open(a.geo, encoding="utf-8"))

    if a.verify:
        n, missing, bad = verify(geo, a.src)
        print(f"read back {n} files")
        print(f"  without GPS : {len(missing)}" + (f"  {missing[:8]}" if missing else ""))
        print(f"  off by >15 m: {len(bad)}" + (f"  {bad[:8]}" if bad else ""))
        return 0 if not missing and not bad else 1

    lines, written, skipped = build_args(geo, a.src, a.max_dt)
    print(f"{len(written)} files to tag, {len(skipped)} skipped")
    for fn, why in skipped[:10]:
        print(f"   skip {fn}: {why}")
    if a.dry_run:
        return 0

    with tempfile.NamedTemporaryFile("w", suffix=".args", delete=False,
                                     encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(lines) + "\n")
        argfile = fh.name
    try:
        r = subprocess.run([EXIFTOOL, "-@", argfile, "-common_args"],
                           capture_output=True, text=True, encoding="utf-8")
        if r.returncode != 0:
            print(r.stderr[:2000], file=sys.stderr)
            return r.returncode
    finally:
        os.unlink(argfile)

    n, missing, bad = verify(geo, a.src)
    print(f"verified {n} files: {len(missing)} without GPS, {len(bad)} off by more than 15 m")
    return 0 if not bad else 1


if __name__ == "__main__":
    raise SystemExit(main())
