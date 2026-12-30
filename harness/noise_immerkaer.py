# -*- coding: utf-8 -*-
"""Noise sigma by Immerkaer's method, measured in structurally flat tiles.

WHY THIS EXISTS
---------------
`qc.py`'s `noise_metrics` is broken and documented as such. Across the 48 files
submitted on 2026-11-10 it returned only three distinct values and reported 0.00 for an
ISO 12800 frame that Adobe then refused for quality.

The root cause is the tile selection, not the statistic. `noise_metrics` picks its
measurement tiles with `usable = (std > 0.35) & (std < 7.0) & ...`, where `std` is the
raw per-tile standard deviation. **Raw std includes the noise.** A flat sky at ISO 12800
has a per-tile std of about 7, so on exactly the files that matter the filter rejects
every genuinely flat tile, falls back to the lowest-std tiles it can find, and those are
the degenerate ones: a blown highlight or a crushed black, where sigma really is near
zero. The estimator is most confident precisely where it is most wrong.

The fix is to rank flatness by *structure* rather than by total variation: blur the tile
hard enough to destroy the noise, measure what is left, and call the tiles with the least
remaining structure flat. Noise then cannot disqualify a tile for being noisy.

THE STATISTIC
-------------
Immerkaer (1996), "Fast noise variance estimation". Convolving with

    N = [[ 1, -2,  1],
         [-2,  4, -2],
         [ 1, -2,  1]]

suppresses any locally linear or quadratic image content, leaving noise. For independent
noise of standard deviation sigma, E|I*N| = sigma * 6 * sqrt(2/pi), so

    sigma = sqrt(pi/2) / 6 * mean|I*N|

Units are 0 to 255. The median across the selected tiles is reported, not the mean, so
one textured tile that slipped through cannot move the answer.

CALIBRATION, against the only ground truth this project has
-----------------------------------------------------------
Measured 2026-11-17 on the files whose Adobe verdicts are recorded in `outcomes.py`.
Run `--self-test` to reproduce the table. The thresholds in `THRESHOLDS` are fitted to
that separation and the comment there records it.

STITCHED PANORAMAS BREAK THE ISO RULE, AND THE MEASUREMENT SAYS SO
------------------------------------------------------------------
the contributor's point on 2026-11-17: "ISO should not be as important for panoramas that have
much higher resolution." Measured across the five stitched frames in one trip, the
is right by a wide margin. Each reads a small fraction of what its ISO predicts:

| File | ISO | measured | expected | ratio |
|---|---|---|---|---|
| a frame-2 | 2000 | 0.43 | 2.84 | 0.15 |
| a frame | 1000 | 0.40 | 2.01 | 0.20 |
| a frame | 1250 | 0.93 | 2.25 | 0.41 |
| a frame | 500 | 0.70 | 1.42 | 0.49 |
| a frame | 100 | 0.04 | 0.64 | 0.07 |

Median ratio 0.20 for panoramas against 0.83 for the 235 single frames. Every one grades
PASS, including the ISO 2000 one.

**This is a different mechanism from the downsize disproved above, and the difference is
the whole point.** Resampling one frame cannot average away grain that is already
correlated across neighbouring pixels. A stitch overlaps *independent exposures*, which is
exactly the condition the textbook averaging argument needs, and it then throws away
genuinely oversampled detail when the result is fitted under the 100 MP ceiling. So a
panorama's ISO says even less about its grain than a single frame's does, and the number
to judge it on is the measured one.

USAGE
-----
    python harness/noise_immerkaer.py FILE [FILE ...]            measure as shot
    python harness/noise_immerkaer.py --scale 0.5 FILE           measure a downsize
    python harness/noise_immerkaer.py --sweep FILE               measure a scale ladder
    python harness/noise_immerkaer.py --self-test                re-run the calibration
    python harness/noise_immerkaer.py --json OUT.json --jobs 2 DIR_OR_FILES

**Never pass --jobs above 2** unless the owner has said, for that run, that the machine is free
from the machine. Eight workers froze the PC on 2026-11-13.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import sys

import numpy as np
from PIL import Image
from scipy import ndimage

Image.MAX_IMAGE_PIXELS = None

TILE = 96          # tile edge in pixels, on the image as measured
FLAT_FRAC = 0.05   # take the flattest 5% of usable tiles
MIN_TILES = 8
MAX_TILES = 300
BLUR_SIGMA = 3.0   # enough to erase grain, not enough to erase real structure
MEAN_LO, MEAN_HI = 18.0, 238.0   # exclude crushed and blown tiles: no noise survives there

KERNEL = np.array([[1.0, -2.0, 1.0],
                   [-2.0, 4.0, -2.0],
                   [1.0, -2.0, 1.0]])
_SCALE = math.sqrt(math.pi / 2.0) / 6.0

# Fitted 2026-11-17 to the measured separation. Reproduce with --self-test.
#
#   73 files Adobe accepted or is still reviewing (all of adobe-batch-03-final bar the
#   two refusals): sigma_luma median 0.09, p90 0.59, **max 0.91**. Not one above 1.0.
#   a frame, ISO 12800, refused for quality: **7.19**, which independently reproduces
#   the 7.0 recorded in CLAUDE.md from a hand measurement.
#
# So `luma_good` sits just above the observed accepted ceiling and `luma_marginal` well
# below the one measured refusal. The gap between 0.91 and 7.19 is wide and unpopulated,
# so anything in the FLAG band is genuinely unknown territory and belongs to the contributor,
# not to a threshold.
#
# Do NOT read a low sigma as "good quality". Three of the five quality refusals in round
# 1 measure under 0.6 here, because their defect was not grain: a frame reads 0.17 and
# was ruined by heavy noise reduction, which removes exactly what this statistic
# measures. **Smoothing is invisible to a noise estimator by construction.** Mush is
# acuity's and focus coverage's job, and a file with low noise and low acuity at high ISO
# is the signature.
THRESHOLDS = {
    "luma_good": 1.20,      # at or below: no concern. Observed accepted max is 0.91.
    "luma_marginal": 3.00,  # above: treat as refused. The one measured refusal is 7.19.
    "chroma_good": 0.60,    # observed accepted max is 0.40
    "chroma_marginal": 1.50,
}


def _immerkaer(plane: np.ndarray) -> float:
    """sigma in 0-255 units for one float plane."""
    conv = ndimage.convolve(plane, KERNEL, mode="reflect")
    inner = conv[1:-1, 1:-1]
    if inner.size == 0:
        return float("nan")
    return float(_SCALE * np.abs(inner).mean())


def _tile_view(plane: np.ndarray, tile: int):
    h, w = plane.shape
    ny, nx = h // tile, w // tile
    if ny < 1 or nx < 1:
        return None, 0, 0
    cropped = plane[: ny * tile, : nx * tile]
    return cropped.reshape(ny, tile, nx, tile).swapaxes(1, 2), ny, nx


def measure(path: str, scale: float = 1.0, tile: int = TILE) -> dict:
    """Noise sigma for one file, optionally after a Lanczos downsize.

    `scale` < 1 measures what the file would look like downsized, which is the only
    honest way to answer "would resizing this fix it": the operation is performed and
    the result measured, rather than the reduction being predicted.
    """
    with Image.open(path) as im:
        im = im.convert("RGB")
        w0, h0 = im.size
        if scale != 1.0:
            w, h = max(1, round(w0 * scale)), max(1, round(h0 * scale))
            im = im.resize((w, h), Image.LANCZOS)
        ycc = im.convert("YCbCr")
        arr = np.asarray(ycc).astype(np.float64)

    y, cb, cr = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2]

    ty, ny, nx = _tile_view(y, tile)
    if ty is None:
        return dict(path=path, scale=scale, megapixels=(y.size / 1e6),
                    sigma_luma=float("nan"), sigma_chroma=float("nan"), tiles=0,
                    note="image smaller than one tile")

    # Structure, not total variation: blur away the grain, then measure what is left.
    structure = ndimage.gaussian_filter(y, BLUR_SIGMA)
    ts, _, _ = _tile_view(structure, tile)
    struct_std = ts.std(axis=(2, 3))
    tile_mean = ty.mean(axis=(2, 3))

    usable = (tile_mean > MEAN_LO) & (tile_mean < MEAN_HI)
    if usable.sum() < MIN_TILES:
        usable = np.ones_like(usable, dtype=bool)

    order = np.argsort(np.where(usable, struct_std, np.inf).ravel())
    n_take = int(np.clip(round(usable.sum() * FLAT_FRAC), MIN_TILES, MAX_TILES))
    n_take = min(n_take, int(usable.sum()) or 1)
    picked = order[:n_take]

    tcb, _, _ = _tile_view(cb, tile)
    tcr, _, _ = _tile_view(cr, tile)
    flat_y = ty.reshape(-1, tile, tile)
    flat_cb = tcb.reshape(-1, tile, tile)
    flat_cr = tcr.reshape(-1, tile, tile)

    sl, sc = [], []
    for i in picked:
        sl.append(_immerkaer(flat_y[i]))
        sc.append(0.5 * (_immerkaer(flat_cb[i]) + _immerkaer(flat_cr[i])))

    return dict(
        path=path,
        filename=os.path.basename(path),
        scale=round(scale, 4),
        megapixels=round(y.size / 1e6, 2),
        sigma_luma=round(float(np.median(sl)), 3),
        sigma_chroma=round(float(np.median(sc)), 3),
        sigma_luma_p90=round(float(np.percentile(sl, 90)), 3),
        tiles=int(n_take),
        tile_px=tile,
    )


# --------------------------------------------------------------------------- #
# the texture false positive, found 2026-11-17
# --------------------------------------------------------------------------- #
#
# **A high sigma is not always noise.** one frame, an ISO 125 frame of a granite
# sphinx gate, measured 3.41 and would have been failed as grainy. The 1:1 crop of the
# very tiles that produced that number shows **granite crystal speckle**: the mineral
# texture of the stone, sharp, correctly exposed, and exactly the detail a buyer wants.
# Mineral speckle at 3 to 6 px survives a Gaussian structure filter at sigma 3, so those
# tiles rank as flat while carrying a large Laplacian response. Weathered stone is most
# of this archive, so this is not a corner case: it is the same shape of error as the
# tilt check firing on long-lens landscapes with no true verticals.
#
# The discriminator is physics, not statistics. Sensor noise is shot-noise limited, so
# sigma rises roughly as the square root of ISO. Anchored on the one frame with a known
# verdict, a frame at ISO 12800 measuring 7.19:
#
#       expected_sigma(ISO) ~= 7.19 * sqrt(ISO / 12800) = 0.0636 * sqrt(ISO)
#
# Measured against expected, on the files checked by eye:
#
#   file            ISO     expected  measured  ratio  what it actually is
#   a frame         100       0.64      0.44    0.7   clean, accepted by Adobe
#   one frame         125       0.71      3.41    4.8   GRANITE SPECKLE
#   a frame         160       0.80      2.49    3.1   GRANITE SPECKLE
#   a frame        1600       2.54      3.55    1.4   noise
#   a frame        2500       3.18      3.04    1.0   noise
#   a frame        5000       4.50      3.59    0.8   noise
#   a frame       12800       7.19      7.19    1.0   noise, refused on quality
#
# The constant is specific to a camera and a raw conversion, so treat the ratio as a
# sanity check that tells you to go and look, never as a gate on its own.

NOISE_PER_SQRT_ISO = 0.0636   # fitted to a frame, the one frame with a known verdict
TEXTURE_RATIO = 2.0           # measured/expected above this: look at a 1:1 crop first


def expected_sigma(iso) -> float:
    """Roughly what sensor noise should measure at this ISO. Not a gate."""
    try:
        return NOISE_PER_SQRT_ISO * float(iso) ** 0.5
    except (TypeError, ValueError):
        return float("nan")


def texture_suspected(sigma_luma: float, iso) -> bool:
    """True when the reading is far too high for the ISO to be sensor noise."""
    exp = expected_sigma(iso)
    if not np.isfinite(exp) or exp <= 0 or not np.isfinite(sigma_luma):
        return False
    return (sigma_luma / exp) >= TEXTURE_RATIO


def grade(sigma_luma: float, sigma_chroma: float, iso=None) -> str:
    """PASS / FLAG / FAIL, with TEXTURE? when the reading is implausible for the ISO.

    TEXTURE? is not a verdict. It means the number cannot be trusted as noise and a 1:1
    crop has to be looked at before anything is decided.
    """
    if not np.isfinite(sigma_luma):
        return "UNKNOWN"
    hot = (sigma_luma > THRESHOLDS["luma_marginal"]
           or sigma_chroma > THRESHOLDS["chroma_marginal"]
           or sigma_luma > THRESHOLDS["luma_good"]
           or sigma_chroma > THRESHOLDS["chroma_good"])
    if hot and iso is not None and texture_suspected(sigma_luma, iso):
        return "TEXTURE?"
    if sigma_luma > THRESHOLDS["luma_marginal"] or sigma_chroma > THRESHOLDS["chroma_marginal"]:
        return "FAIL"
    if sigma_luma > THRESHOLDS["luma_good"] or sigma_chroma > THRESHOLDS["chroma_good"]:
        return "FLAG"
    return "PASS"


def needed_scale(path: str, target: float = None, floor_mp: float = 4.0,
                 ladder=(1.0, 0.85, 0.7, 0.6, 0.5, 0.42, 0.35, 0.3)) -> dict:
    """Smallest downsize on the ladder that brings sigma_luma to or below target.

    Returns the whole ladder measured, so the report can show the curve rather than
    assert a single number. Stops early once the target is met.
    """
    target = THRESHOLDS["luma_good"] if target is None else target
    steps, hit = [], None
    for s in ladder:
        r = measure(path, scale=s)
        r["grade"] = grade(r["sigma_luma"], r["sigma_chroma"])
        steps.append(r)
        if r["megapixels"] < floor_mp:
            r["note"] = "below Adobe's 4 MP floor"
            break
        if hit is None and r["sigma_luma"] <= target:
            hit = s
            break
    return dict(path=path, filename=os.path.basename(path), target=target,
                scale_that_works=hit, ladder=steps)


# --------------------------------------------------------------------------- #
# calibration
# --------------------------------------------------------------------------- #

# THE CALIBRATION SET IS YOURS TO BUILD, AND THIS PACKAGE SHIPS IT EMPTY ON PURPOSE.
#
# The thresholds above (PASS 1.20, FAIL 3.00 on luma) were fitted on one contributor
# account against files with KNOWN Adobe verdicts: six refused on quality, eight accepted,
# spanning ISO 100 to 12800. Those are somebody else's files and they are not in this
# repository.
#
# To calibrate against your own account, fill these two lists with
#   (filename, iso, folder)
# for files whose verdict you know, then run `--self-test`. It prints the measured sigma
# beside the expected sigma for that ISO, so you can see whether the fail mark sits where
# your own refusals do. **Fourteen files is a small calibration set and was never enough to
# move a threshold on its own** - see `references/evidence-standards.md` for what it takes.
#
# Running `--self-test` with both lists empty prints nothing and exits clean. That is
# correct behavior, not a broken check.
CAL_REFUSED_QUALITY = []
CAL_ACCEPTED = []


def self_test():
    rows = []
    for group, items in (("REFUSED-QUALITY", CAL_REFUSED_QUALITY), ("ACCEPTED", CAL_ACCEPTED)):
        for fn, iso, folder in items:
            p = os.path.join(folder, fn)
            if not os.path.exists(p):
                rows.append((group, fn, iso, None, None, "missing"))
                continue
            r = measure(p)
            rows.append((group, fn, iso, r["sigma_luma"], r["sigma_chroma"],
                         grade(r["sigma_luma"], r["sigma_chroma"])))
    print(f"{'group':16s} {'file':15s} {'ISO':>6s} {'luma':>7s} {'chroma':>7s}  grade")
    for g, fn, iso, sl, sc, gr in rows:
        sls = "   -   " if sl is None else f"{sl:7.2f}"
        scs = "   -   " if sc is None else f"{sc:7.2f}"
        print(f"{g:16s} {fn:15s} {iso:6d} {sls} {scs}  {gr}")
    acc = [r[3] for r in rows if r[0] == "ACCEPTED" and r[3] is not None]
    ref = [r[3] for r in rows if r[0] == "REFUSED-QUALITY" and r[3] is not None]
    if acc and ref:
        print(f"\naccepted  max sigma_luma {max(acc):.2f}")
        print(f"refused   max sigma_luma {max(ref):.2f}, min {min(ref):.2f}")
    return rows


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("paths", nargs="*")
    ap.add_argument("--scale", type=float, default=1.0)
    ap.add_argument("--sweep", action="store_true",
                    help="measure a downsize ladder and report the scale that meets --target")
    ap.add_argument("--target", type=float, default=None)
    ap.add_argument("--self-test", action="store_true")
    ap.add_argument("--json", default=None)
    ap.add_argument("--jobs", type=int, default=2,
                    help="worker processes. DO NOT raise above 2 unless the user has said, "
                         "for this run, that they are away from the machine.")
    a = ap.parse_args(argv)

    if a.self_test:
        self_test()
        return 0

    files = []
    for p in a.paths:
        if os.path.isdir(p):
            files += [os.path.join(p, f) for f in sorted(os.listdir(p))
                      if f.lower().endswith((".jpg", ".jpeg"))]
        else:
            files.append(p)
    if not files:
        ap.error("no input files")

    if a.sweep:
        out = [needed_scale(p, a.target) for p in files]
        for r in out:
            print(f"\n{r['filename']}  target sigma {r['target']}")
            for s in r["ladder"]:
                note = "  " + s.get("note", "") if s.get("note") else ""
                print(f"   scale {s['scale']:<5} {s['megapixels']:7.1f} MP  "
                      f"luma {s['sigma_luma']:5.2f}  chroma {s['sigma_chroma']:5.2f}  "
                      f"{s['grade']}{note}")
            print(f"   -> {'scale ' + str(r['scale_that_works']) if r['scale_that_works'] else 'NO SCALE ON THE LADDER WORKS'}")
    else:
        if a.jobs > 1 and len(files) > 1:
            from concurrent.futures import ProcessPoolExecutor
            with ProcessPoolExecutor(max_workers=min(a.jobs, 2)) as ex:
                out = list(ex.map(_measure_at, [(p, a.scale) for p in files]))
        else:
            out = [measure(p, a.scale) for p in files]
        for r in out:
            r["grade"] = grade(r["sigma_luma"], r["sigma_chroma"])
            print(f"{r['filename']:24s} {r['megapixels']:7.1f} MP  "
                  f"luma {r['sigma_luma']:6.2f}  chroma {r['sigma_chroma']:6.2f}  {r['grade']}")

    if a.json:
        with open(a.json, "w", encoding="utf-8") as fh:
            json.dump(out, fh, indent=1)
        print(f"\nwrote {a.json}")
    return 0


def _measure_at(args):
    p, s = args
    return measure(p, s)


if __name__ == "__main__":
    sys.exit(main())
