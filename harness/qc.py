#!/usr/bin/env python
"""
Adobe Stock technical QC harness.

Tier 1: hard gates (resolution, file size, format, color space, upscaling, filename).
Tier 2: reviewer simulation (edge acuity, focus coverage, noise, clipping, color,
        chromatic aberration, sharpening halos, recompression, tilt, dust, near-dupes).

Reads JPEGs read-only. Writes a JSON + CSV report, 1600px previews and 100% crops.

Usage:
  python qc.py --src <folder> --out <folder> [--limit N] [--no-derivatives]
"""
from __future__ import annotations

import argparse
import json
import math
import os
import subprocess
import sys
from dataclasses import dataclass, field, asdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from config import EXIFTOOL          # $EXIFTOOL, else "exiftool" on PATH

import numpy as np
from PIL import Image, ImageCms
from scipy import ndimage

Image.MAX_IMAGE_PIXELS = None

# ---------------------------------------------------------------------------
# Thresholds. Every number here is a tunable. Provenance is noted so they can be
# refitted once real Adobe accept/reject outcomes exist.
# ---------------------------------------------------------------------------
T = {
    # Tier 1, from Adobe published requirements
    "mp_min": 4.0,
    "mp_max": 100.0,
    "bytes_max": 45 * 1000 * 1000,
    "bytes_warn": 40 * 1000 * 1000,
    "filename_max": 30,

    # Tier 2, from the physics of sampling plus Adobe's "sharp at 100%" standard.
    # rise_10_90 in pixels on the sharpest edges in the frame.
    # ~1.0-1.5 px = pixel/diffraction limited. >2.5 px = visibly soft at 100%.
    "acuity_good": 1.70,
    "acuity_marginal": 2.40,
    "acuity_target_after_resize": 1.45,

    # fraction of textured area whose contrast-invariant sharpness index is within
    # 60% of the frame's own peak. Answers "is the area in focus large enough",
    # which Adobe moderators cite as a refusal cause distinct from global softness.
    "focus_cov_good": 0.55,
    "focus_cov_marginal": 0.32,

    # noise sigma in 0-255 units, estimated in the flattest tiles.
    #
    # BROKEN AS OF 2026-11-13. DO NOT TRUST THESE NUMBERS.
    # Over the 48 files submitted on 2026-11-10 the estimator returned only three
    # distinct values: 0.00 (38 files), 1.48 (8) and 0.59 (1). It reported 0.00 for
    # a frame, an ISO 12800 frame whose true flat-tile sigma is 7.0 by Immerkaer's
    # method. Adobe refused that file for quality. The estimator is measuring the
    # JPEG quantisation floor, not sensor noise, so it cannot see noise at all.
    #
    # Until it is rewritten, ISO is the usable proxy: of the 48 submitted, nothing
    # above ISO 800 was accepted (0 of 3), and ISO 800 or below ran 34 of 45.
    "noise_luma_good": 1.6,
    "noise_luma_marginal": 3.0,
    "noise_chroma_good": 1.1,
    "noise_chroma_marginal": 2.2,

    # ISO ceiling, fitted to the 2026-11-10 outcomes rather than to physics.
    # Advisory only until the noise estimator is fixed; see outcomes.py.
    "iso_good": 800,
    "iso_marginal": 1600,

    # clipping as fraction of all pixels
    "clip_high_good": 0.0030,
    "clip_high_marginal": 0.0120,
    "clip_low_good": 0.0150,
    "clip_low_marginal": 0.0450,

    # Black point: RETIRED 2026-11-30. The check is gone; the numbers stay because
    # `luma_p01` is still measured and reported, and because the next person to notice
    # that refused frames look hazy should find this note before rebuilding the check.
    #
    # It was added on 2026-11-19 out of round 3, where it was the only metric that both
    # sat outside the null band on batch 04 and split all five matched pairs the same
    # way. Round 4 killed it, and killed it three separate ways:
    #
    #   * Pooled over four batches of one trip, 58 quality refusals against 128 accepted
    #     files, AUC 0.48. The null band at that sample size is 0.42 to 0.58. Dead center.
    #   * Within batch 06, 19 against 19, AUC 0.53. Nothing.
    #   * Within batch 07 the sign REVERSED, AUC 0.35: the refused frames had the DEEPER
    #     blacks, which is the opposite of the mechanism the check was built on.
    #
    # And the original number did not survive re-running either. CLAUDE.md recorded
    # "AUC 0.22" for round 3; re-run against the same verdicts file it comes out 0.63,
    # inside the null band. The medians were right, the separation claim was not.
    #
    # THE LESSON IS NOT ABOUT BLACK POINTS. A metric that is outside the band on one
    # round, has a believable physical story, and splits the matched pairs is STILL only
    # one round. The matched pairs were five frames, the band was fitted to 22 against
    # 12, and both agreed by luck. Make the next such finding wait for its second round
    # before it goes into T at all.
    "black_point_good": 10.0,       # unused, kept so an old qc.json still loads
    "black_point_marginal": 16.0,   # unused

    # neutral-pixel Lab cast, mean |a| or |b|. Real scenes carry legitimate casts
    # from warm stone or overcast sky, so this is deliberately loose.
    "cast_good": 5.0,
    "cast_marginal": 9.5,

    # fraction of pixels that are both very saturated and very bright
    "oversat_good": 0.010,
    "oversat_marginal": 0.040,

    # lateral chromatic aberration, median R-vs-B edge offset in px
    "ca_good": 0.45,
    "ca_marginal": 0.90,

    # Sharpening overshoot as a fraction of step amplitude, median over step edges.
    # Calibrated by eye against 100% crops: ~0.10-0.14 is ordinary capture
    # sharpening and invisible; halos become objectionable above roughly 0.25.
    "halo_good": 0.160,
    "halo_marginal": 0.260,

    # JPEG 8px-grid blockiness ratio (1.0 = no grid signature)
    "block_good": 1.06,
    "block_marginal": 1.15,

    # tilt in degrees, only applied when the line evidence is strong
    "tilt_good": 0.45,
    "tilt_marginal": 1.00,
    "tilt_min_evidence": 0.045,

    # Scene grouping. Adobe caps submissions at three variations of one
    # photographed scenario, so a "scene" is primarily a burst of shooting in one
    # place, detected by capture-time gaps, with visual similarity used only to
    # merge across a longer pause.
    "scene_gap_seconds": 330,
    "dupe_hamming": 46,
    "dupe_seconds": 1800,
    "variations_per_scene": 3,
}

VERDICT_ORDER = {"PASS": 0, "FLAG": 1, "FAIL": 2}


def worse(a: str, b: str) -> str:
    return a if VERDICT_ORDER[a] >= VERDICT_ORDER[b] else b


def grade(value: float, good: float, marginal: float, higher_is_worse=True) -> str:
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return "PASS"
    if higher_is_worse:
        if value <= good:
            return "PASS"
        return "FLAG" if value <= marginal else "FAIL"
    else:
        if value >= good:
            return "PASS"
        return "FLAG" if value >= marginal else "FAIL"


# ---------------------------------------------------------------------------
# EXIF
# ---------------------------------------------------------------------------
def read_exif(folder: str, names: list[str]) -> dict:
    cmd = [EXIFTOOL, "-json", "-n", "-charset", "filename=utf8"] + [
        os.path.join(folder, n) for n in names
    ]
    try:
        raw = subprocess.run(cmd, capture_output=True, text=True, timeout=600).stdout
        data = json.loads(raw) if raw.strip() else []
    except Exception as exc:  # pragma: no cover
        print(f"exiftool failed: {exc}", file=sys.stderr)
        return {}
    return {os.path.basename(d.get("SourceFile", "")): d for d in data}


# ---------------------------------------------------------------------------
# Image loading
# ---------------------------------------------------------------------------
SRGB = ImageCms.createProfile("sRGB")


def jpeg_quality(path: str):
    """Approximate the JPEG quality setting from the luma quantisation table.

    Uses the IJG scaling relation between the standard table and the stored one.
    Low values mean the file was compressed hard, which Adobe calls out as
    irreparable pixelation.
    """
    std_lum = np.array([
        16, 11, 10, 16, 24, 40, 51, 61, 12, 12, 14, 19, 26, 58, 60, 55,
        14, 13, 16, 24, 40, 57, 69, 56, 14, 17, 22, 29, 51, 87, 80, 62,
        18, 22, 37, 56, 68, 109, 103, 77, 24, 35, 55, 64, 81, 104, 113, 92,
        49, 64, 78, 87, 103, 121, 120, 101, 72, 92, 95, 98, 112, 100, 103, 99],
        dtype=np.float64)
    try:
        q = Image.open(path).quantization
        tbl = np.array(q[0], dtype=np.float64)
        if tbl.size != 64:
            return None
        ratios = tbl / std_lum
        s = float(np.median(ratios)) * 100.0
        quality = (200.0 - s) / 2.0 if s >= 100 else 5000.0 / s
        return round(float(np.clip(quality, 1, 100)), 1)
    except Exception:
        return None


def load_rgb(path: str):
    """Return (rgb uint8 HxWx3, icc_profile_description, converted_to_srgb)."""
    im = Image.open(path)
    icc = im.info.get("icc_profile")
    desc = None
    converted = False
    if icc:
        try:
            prof = ImageCms.ImageCmsProfile(io_bytes(icc))
            desc = ImageCms.getProfileDescription(prof).strip()
            if "sRGB" not in desc:
                im = ImageCms.profileToProfile(im, prof, SRGB, outputMode="RGB")
                converted = True
        except Exception:
            desc = "unreadable"
    if im.mode != "RGB":
        im = im.convert("RGB")
    return np.asarray(im), desc, converted


def io_bytes(b: bytes):
    import io as _io

    return _io.BytesIO(b)


# ---------------------------------------------------------------------------
# Tier 2 metrics
# ---------------------------------------------------------------------------
def luma(rgb: np.ndarray) -> np.ndarray:
    a = rgb.astype(np.float32)
    return 0.299 * a[..., 0] + 0.587 * a[..., 1] + 0.114 * a[..., 2]


def edge_metrics(gray: np.ndarray, rgb: np.ndarray, n_edges=2000, half=6.0):
    """Edge rise distance, sharpening overshoot and lateral CA from 1-D edge profiles.

    For a step edge of amplitude A blurred by a Gaussian of width sigma, the peak
    first derivative is A / (sigma * sqrt(2*pi)). Inverting gives sigma, and the
    10-90% rise distance is 2.563 * sigma. Taking a low percentile over the
    strongest edges in the frame gives the best acuity the file actually achieves,
    which is what a reviewer sees when zooming to 100% on the sharpest detail.
    """
    gy, gx = np.gradient(gray)
    mag = np.hypot(gx, gy)
    b = 48
    mag[:b, :] = 0
    mag[-b:, :] = 0
    mag[:, :b] = 0
    mag[:, -b:] = 0

    k = min(n_edges, max(200, mag.size // 20000))
    flat = mag.ravel()
    idx = np.argpartition(flat, -k)[-k:]
    ys, xs = np.unravel_index(idx, mag.shape)
    g = mag[ys, xs]
    ux = gx[ys, xs] / (g + 1e-9)
    uy = gy[ys, xs] / (g + 1e-9)

    step = 0.5
    t = np.arange(-half, half + step, step, dtype=np.float32)
    yy = ys[None, :] + uy[None, :] * t[:, None]
    xx = xs[None, :] + ux[None, :] * t[:, None]

    prof = ndimage.map_coordinates(gray, [yy, xx], order=1, mode="nearest")
    amp = prof.max(axis=0) - prof.min(axis=0)
    d = np.abs(np.diff(prof, axis=0)) / step
    dmax = d.max(axis=0)

    # Only genuine step edges are valid for this model. Thin lines and texture give
    # a profile whose two ends sit at the same level, which would read as a huge
    # false overshoot and bias the rise estimate. Require the two plateaus to be
    # separated by most of the profile's amplitude.
    start = prof[:3].mean(axis=0)
    end = prof[-3:].mean(axis=0)
    stepness = np.abs(end - start) / (amp + 1e-6)
    keep = (amp > 22.0) & (dmax > 1e-6) & (stepness > 0.72)
    if keep.sum() < 30:
        keep = (amp > 10.0) & (dmax > 1e-6) & (stepness > 0.60)
    if keep.sum() < 10:
        return dict(acuity_p10=float("nan"), acuity_median=float("nan"),
                    halo=float("nan"), ca_px=float("nan"), n_edges=int(keep.sum()))

    # amplitude of the step itself, not of the whole sampled window
    step_amp = np.abs(end - start)[keep]
    sigma = step_amp / (dmax[keep] * math.sqrt(2 * math.pi))
    rise = 2.563 * sigma

    # Sharpening halo. Measured only in the ring 1.5 to 3.5 px either side of the
    # edge, against a plateau read 4.5 to 6 px out. Using the whole window maximum
    # instead would pick up any unrelated bright detail near the edge and report a
    # halo that is not there.
    p = prof[:, keep]
    nhalf = int(half / step)                       # index of the edge center
    near_lo, near_hi = nhalf - 7, nhalf - 3        # 1.5 to 3.5 px on the low side
    far_lo = 0, 3                                  # 4.5 to 6 px on the low side
    left_near = p[near_lo:near_hi + 1]
    left_far = p[0:3].mean(axis=0)
    right_near = p[nhalf + 3:nhalf + 8]
    right_far = p[-3:].mean(axis=0)

    rising = (end - start)[keep] > 0
    # bright side overshoot
    bright_near = np.where(rising, right_near.max(axis=0), left_near.max(axis=0))
    bright_far = np.where(rising, right_far, left_far)
    dark_near = np.where(rising, left_near.min(axis=0), right_near.min(axis=0))
    dark_far = np.where(rising, left_far, right_far)
    over = (bright_near - bright_far) / (step_amp + 1e-6)
    under = (dark_far - dark_near) / (step_amp + 1e-6)
    halo_pair = np.maximum(over, under)
    halo = float(np.median(halo_pair))
    halo_p90 = float(np.percentile(halo_pair, 90))

    # lateral CA: steepest-point offset between the R and B channels
    try:
        yk = yy[:, keep]
        xk = xx[:, keep]
        pr = ndimage.map_coordinates(rgb[..., 0].astype(np.float32), [yk, xk], order=1, mode="nearest")
        pb = ndimage.map_coordinates(rgb[..., 2].astype(np.float32), [yk, xk], order=1, mode="nearest")
        ca = float(np.median(np.abs(_steepest(pr, step) - _steepest(pb, step))))
    except Exception:
        ca = float("nan")

    return dict(
        acuity_p10=float(np.percentile(rise, 10)),
        acuity_median=float(np.median(rise)),
        halo=halo,
        halo_p90=halo_p90,
        ca_px=ca,
        n_edges=int(keep.sum()),
    )


def _steepest(prof: np.ndarray, step: float) -> np.ndarray:
    """Sub-pixel position of the steepest point of each column profile."""
    d = np.abs(np.diff(prof, axis=0))
    i = d.argmax(axis=0)
    n = d.shape[0]
    i = np.clip(i, 1, n - 2)
    cols = np.arange(d.shape[1])
    y0 = d[i - 1, cols]
    y1 = d[i, cols]
    y2 = d[i + 1, cols]
    denom = (y0 - 2 * y1 + y2)
    delta = np.where(np.abs(denom) > 1e-9, 0.5 * (y0 - y2) / np.where(np.abs(denom) > 1e-9, denom, 1.0), 0.0)
    delta = np.clip(delta, -1.0, 1.0)
    return (i + delta) * step


def tile_stats(gray: np.ndarray, tile=64):
    """Per-tile contrast, acutance and a contrast-invariant sharpness index.

    The index is mean|laplacian| / mean|gradient|. For an edge blurred by a
    Gaussian of width sigma both terms scale with the edge amplitude, so their
    ratio cancels contrast and varies as 1/sigma. A smooth dark wall and a bright
    textured facade that are equally in focus therefore score the same, which a
    plain acutance map gets badly wrong.
    """
    h, w = gray.shape
    H, W = h // tile, w // tile
    g = gray[: H * tile, : W * tile]
    lap = np.abs(ndimage.laplace(g))
    gy, gx = np.gradient(g)
    gm = np.hypot(gx, gy)
    gv = g.reshape(H, tile, W, tile).swapaxes(1, 2)
    lv = lap.reshape(H, tile, W, tile).swapaxes(1, 2)
    mv = gm.reshape(H, tile, W, tile).swapaxes(1, 2)
    std = gv.std(axis=(2, 3))
    acut = lv.mean(axis=(2, 3))
    grad = mv.mean(axis=(2, 3))
    sharp_idx = acut / (grad + 1e-6)
    mean = gv.mean(axis=(2, 3))
    return std, acut, mean, grad, sharp_idx


def focus_coverage(std: np.ndarray, sharp_idx: np.ndarray, grad: np.ndarray):
    # a tile needs real detail to be judged at all: both contrast and gradient
    textured = (std > 6.0) & (grad > 1.2)
    if textured.sum() < 12:
        return dict(focus_coverage=float("nan"), textured_frac=float(textured.mean()),
                    peak_sharp_idx=float("nan"))
    vals = sharp_idx[textured]
    peak = float(np.percentile(vals, 95))
    cov = float((vals >= 0.60 * peak).mean())
    return dict(focus_coverage=cov, textured_frac=float(textured.mean()), peak_sharp_idx=peak)


def noise_metrics(rgb: np.ndarray, gray: np.ndarray, std: np.ndarray, mean: np.ndarray, tile=64):
    """Noise sigma by MAD of a high-pass residual, measured in low-detail tiles.

    Tiles must be flat but not degenerate. A perfectly uniform tile is either a
    blown sky or a crushed black, and reports sigma 0, which would hide real noise
    elsewhere in the frame. So candidates are drawn from a low-but-nonzero
    contrast band and from usable midtones.
    """
    usable = (std > 0.35) & (std < 7.0) & (mean > 12) & (mean < 248)
    if usable.sum() < 4:
        usable = (std < 10.0) & (mean > 8) & (mean < 251)
    if usable.sum() < 1:
        return dict(noise_luma=float("nan"), noise_cb=float("nan"),
                    noise_cr=float("nan"), noise_chroma=float("nan"), noise_tiles=0)
    # Sample both the flattest tiles (sky banding shows there) and the darkest
    # usable tiles (shadow noise shows there). Taking only the flattest reports a
    # clean sky and hides noisy shadows.
    idx = np.argwhere(usable)
    flat_order = idx[np.argsort(std[usable])][:50]
    dark_order = idx[np.argsort(mean[usable])][:50]
    seen, cand = set(), []
    for y, x in np.vstack([flat_order, dark_order]):
        if (y, x) not in seen:
            seen.add((y, x))
            cand.append((y, x))

    ycbcr = np.asarray(Image.fromarray(rgb).convert("YCbCr"), dtype=np.float32)
    out = {"noise_tiles": int(len(cand))}
    per_tile = {}
    for name, plane in (("luma", ycbcr[..., 0]), ("cb", ycbcr[..., 1]), ("cr", ycbcr[..., 2])):
        sigs = []
        for y, x in cand:
            blk = plane[y * tile:(y + 1) * tile, x * tile:(x + 1) * tile]
            hp = blk - ndimage.median_filter(blk, size=3)
            mad = np.median(np.abs(hp - np.median(hp)))
            sigs.append(1.4826 * mad)
        per_tile[name] = sigs
        out[f"noise_{name}"] = float(np.percentile(sigs, 80)) if sigs else float("nan")
    out["noise_chroma"] = float(np.nanmax([out["noise_cb"], out["noise_cr"]]))
    dark = [s for (y, x), s in zip(cand, per_tile["luma"]) if mean[y, x] < 70]
    out["noise_shadow"] = float(np.percentile(dark, 80)) if dark else float("nan")
    return out


def exposure_metrics(rgb: np.ndarray):
    a = rgb
    n = a.shape[0] * a.shape[1]
    hi = float(((a >= 254).all(axis=2)).sum() / n)
    hi_any = float(((a >= 255).any(axis=2)).sum() / n)
    lo = float(((a <= 1).all(axis=2)).sum() / n)
    g = luma(a)
    return dict(clip_high=hi, clip_high_any=hi_any, clip_low=lo,
                luma_mean=float(g.mean()), luma_p01=float(np.percentile(g, 1)),
                luma_p99=float(np.percentile(g, 99)))


def colour_metrics(rgb: np.ndarray):
    """Neutral-pixel Lab cast and an oversaturation fraction, on a subsample."""
    a = rgb[::4, ::4].astype(np.float32) / 255.0
    lin = np.where(a <= 0.04045, a / 12.92, ((a + 0.055) / 1.055) ** 2.4)
    m = np.array([[0.4124, 0.3576, 0.1805],
                  [0.2126, 0.7152, 0.0722],
                  [0.0193, 0.1192, 0.9505]], dtype=np.float32)
    xyz = lin @ m.T
    wp = np.array([0.95047, 1.0, 1.08883], dtype=np.float32)
    r = xyz / wp
    f = np.where(r > 0.008856, np.cbrt(r), 7.787 * r + 16.0 / 116.0)
    L = 116 * f[..., 1] - 16
    A = 500 * (f[..., 0] - f[..., 1])
    B = 200 * (f[..., 1] - f[..., 2])
    chroma = np.hypot(A, B)
    mid = (L > 18) & (L < 92)
    near = mid & (chroma < 14)
    if near.sum() > 500:
        cast = float(max(abs(A[near].mean()), abs(B[near].mean())))
        cast_vec = (float(A[near].mean()), float(B[near].mean()))
    else:
        cast, cast_vec = float("nan"), (float("nan"), float("nan"))

    mx = a.max(axis=2)
    mn = a.min(axis=2)
    sat = np.where(mx > 1e-6, (mx - mn) / np.maximum(mx, 1e-6), 0.0)
    oversat = float(((sat > 0.90) & (mx > 0.88)).mean())
    return dict(cast=cast, cast_a=cast_vec[0], cast_b=cast_vec[1],
                oversat=oversat, chroma_mean=float(chroma[mid].mean()) if mid.sum() else float("nan"))


def blockiness(gray: np.ndarray):
    g = gray[::2, ::2] if gray.size > 30_000_000 else gray
    d = np.abs(np.diff(g, axis=1))
    cols = np.arange(d.shape[1])
    on = cols % 8 == 7
    if on.sum() == 0 or (~on).sum() == 0:
        return float("nan")
    a = float(d[:, on].mean())
    b = float(d[:, ~on].mean())
    return a / b if b > 1e-9 else float("nan")


def tilt_metrics(gray: np.ndarray):
    g = ndimage.zoom(gray, 0.25, order=1)
    gy, gx = np.gradient(g)
    mag = np.hypot(gx, gy)
    thr = np.percentile(mag, 99.0)
    sel = mag > thr
    if sel.sum() < 400:
        return dict(tilt_h=float("nan"), tilt_v=float("nan"), tilt_evidence=0.0)
    ang = (np.degrees(np.arctan2(gy[sel], gx[sel])) + 90.0) % 180.0  # edge orientation
    wts = mag[sel]
    hist, edges = np.histogram(ang, bins=360, range=(0, 180), weights=wts)
    hist = ndimage.gaussian_filter1d(hist, 1.5, mode="wrap")
    centers = 0.5 * (edges[1:] + edges[:-1])
    total = hist.sum() + 1e-9

    def peak_near(target, span=7.0):
        m = np.abs(((centers - target + 90) % 180) - 90) <= span
        if not m.any():
            return float("nan"), 0.0
        sub = hist[m]
        c = centers[m]
        i = int(sub.argmax())
        off = ((c[i] - target + 90) % 180) - 90
        return float(off), float(sub.sum() / total)

    off_h, ev_h = peak_near(0.0)
    off_v, ev_v = peak_near(90.0)

    # Distinguish a rotated frame from converging verticals. Pointing the camera
    # up at a building splits the vertical edges into two lobes either side of 90
    # degrees. A rotated frame shifts them together as one lobe. Rotating a
    # converging frame to "level" makes it worse, so the two must not be confused.
    band = np.abs(centers - 90.0) <= 14.0
    sub, csub = hist[band], centers[band]
    converging = False
    lobe_sep = 0.0
    if sub.size > 6 and sub.max() > 0:
        peaks = [i for i in range(1, sub.size - 1)
                 if sub[i] > sub[i - 1] and sub[i] >= sub[i + 1] and sub[i] > 0.30 * sub.max()]
        if len(peaks) >= 2:
            lobe_sep = float(csub[peaks[-1]] - csub[peaks[0]])
            left = any(csub[i] < 89.0 for i in peaks)
            right = any(csub[i] > 91.0 for i in peaks)
            converging = bool(left and right and lobe_sep >= 2.0)

    return dict(tilt_h=off_h, tilt_v=off_v, tilt_evidence=float(max(ev_h, ev_v)),
                tilt_ev_h=ev_h, tilt_ev_v=ev_v,
                converging_verticals=converging, vertical_lobe_sep=lobe_sep)


def dust_metrics(gray: np.ndarray):
    """Dark compact blobs sitting inside genuinely smooth regions: sensor dust.

    The hard part is not finding dark blobs, it is not finding texture. The filter
    therefore demands a very smooth 21px neighbourhood, a blob depth well above the
    local noise floor, a small compact shape and near-circular extent.
    """
    scale_f = 0.34
    g = ndimage.zoom(gray, scale_f, order=1)
    dog = ndimage.gaussian_filter(g, 1.0) - ndimage.gaussian_filter(g, 3.0)

    k = np.ones((21, 21), dtype=np.float32) / 441.0
    m = ndimage.convolve(g, k, mode="nearest")
    m2 = ndimage.convolve(g * g, k, mode="nearest")
    loc_std = np.sqrt(np.maximum(m2 - m * m, 0.0))

    smooth = loc_std < 1.1
    cand = (dog < -2.8) & smooth & (g > 30) & (g < 250)
    lbl, n = ndimage.label(cand)
    if n == 0:
        return dict(dust_count=0, dust_coords=[])
    objs = ndimage.find_objects(lbl)
    sizes = ndimage.sum(cand, lbl, range(1, n + 1))
    keep = []
    for i, (sl, s) in enumerate(zip(objs, sizes), start=1):
        if not (4 <= s <= 150):
            continue
        hh = sl[0].stop - sl[0].start
        ww = sl[1].stop - sl[1].start
        if max(hh, ww) > 16 or min(hh, ww) < 2:
            continue
        if max(hh, ww) / max(1, min(hh, ww)) > 2.2:   # elongated means a line, not dust
            continue
        if s / float(hh * ww) < 0.45:                  # not compact
            continue
        keep.append(i)
    cents = ndimage.center_of_mass(cand, lbl, keep) if keep else []
    inv = gray.shape[0] / g.shape[0]
    coords = [[int(round(c[1] * inv)), int(round(c[0] * inv))] for c in cents][:40]
    return dict(dust_count=len(keep), dust_coords=coords)


def dhash(gray: np.ndarray, size=16) -> int:
    im = Image.fromarray(gray.astype(np.uint8)).resize((size + 1, size), Image.LANCZOS)
    a = np.asarray(im, dtype=np.int16)
    bits = (a[:, 1:] > a[:, :-1]).ravel()
    v = 0
    for b in bits:
        v = (v << 1) | int(b)
    return v


# ---------------------------------------------------------------------------
# Verdict assembly
# ---------------------------------------------------------------------------
def assess(rec: dict) -> dict:
    checks = {}

    mp = rec["megapixels"]
    checks["resolution"] = ("FAIL" if (mp < T["mp_min"] or mp > T["mp_max"]) else "PASS",
                            f"{mp:.1f} MP")
    size = rec["bytes"]
    checks["file_size"] = (
        "FAIL" if size > T["bytes_max"] else ("FLAG" if size > T["bytes_warn"] else "PASS"),
        f"{size/1e6:.1f} MB")

    icc = (rec.get("icc") or "").lower()
    exif_cs = str(rec.get("exif_colorspace"))
    if icc and "srgb" in icc:
        cs_v, cs_m = "PASS", rec["icc"]
    elif not icc and exif_cs == "1":
        cs_v, cs_m = "FLAG", "sRGB flagged in EXIF but no ICC profile embedded"
    elif icc:
        cs_v, cs_m = "FAIL", f"{rec['icc']} - Adobe requires sRGB"
    else:
        cs_v, cs_m = "FAIL", "no color profile and no sRGB EXIF flag"
    checks["color_space"] = (cs_v, cs_m)

    nm = len(rec["filename"])
    checks["filename"] = ("FLAG" if nm > T["filename_max"] else "PASS", f"{nm} chars")

    a = rec.get("acuity_p10")
    checks["acuity"] = (grade(a, T["acuity_good"], T["acuity_marginal"]),
                        f"sharpest edges rise in {a:.2f} px" if a == a else "no measurable edges")

    fc = rec.get("focus_coverage")
    checks["focus_coverage"] = (grade(fc, T["focus_cov_good"], T["focus_cov_marginal"], False),
                               f"{fc*100:.0f}% of textured area near peak sharpness" if fc == fc else "n/a")

    nl, nc = rec.get("noise_luma"), rec.get("noise_chroma")
    checks["noise_luma"] = (grade(nl, T["noise_luma_good"], T["noise_luma_marginal"]), f"sigma {nl:.2f}")
    checks["noise_chroma"] = (grade(nc, T["noise_chroma_good"], T["noise_chroma_marginal"]), f"sigma {nc:.2f}")

    ch, cl = rec["clip_high"], rec["clip_low"]
    checks["highlights"] = (grade(ch, T["clip_high_good"], T["clip_high_marginal"]), f"{ch*100:.2f}% blown")
    checks["shadows"] = (grade(cl, T["clip_low_good"], T["clip_low_marginal"]), f"{cl*100:.2f}% crushed")

    # Black point: the check that used to live here was RETIRED 2026-11-30 after round 4
    # measured it at AUC 0.48 pooled and found the sign reversed in batch 07. See the
    # long note on black_point_good in T. `luma_p01` is still measured and still appears
    # in qc.json; it simply no longer produces a verdict, because it never earned one.

    # White balance can only ever be advisory here. The metric reads the color of
    # the least saturated pixels, and in a scene built from warm limestone or red
    # trachyte those pixels are genuinely warm, not mis-balanced. It is capped at
    # FLAG so it can never fail a file on its own; a human decides.
    cast = rec.get("cast")
    wb = grade(cast, T["cast_good"], T["cast_marginal"])
    checks["white_balance"] = ("FLAG" if wb == "FAIL" else wb,
                              f"neutral cast {cast:.1f} Lab, advisory only"
                              if cast == cast else "no neutrals found")

    os_ = rec["oversat"]
    checks["saturation"] = (grade(os_, T["oversat_good"], T["oversat_marginal"]), f"{os_*100:.2f}% neon pixels")

    ca = rec.get("ca_px")
    checks["chromatic_aberration"] = (grade(ca, T["ca_good"], T["ca_marginal"]),
                                      f"{ca:.2f} px R/B offset" if ca == ca else "n/a")

    hl = rec.get("halo")
    checks["sharpening_halos"] = (grade(hl, T["halo_good"], T["halo_marginal"]),
                                  f"overshoot {hl*100:.1f}% of edge amplitude" if hl == hl else "n/a")

    bk = rec.get("blockiness")
    checks["recompression"] = (grade(bk, T["block_good"], T["block_marginal"]),
                               f"8px grid ratio {bk:.3f}" if bk == bk else "n/a")

    ev = rec.get("tilt_evidence", 0.0)
    th, tv = rec.get("tilt_h"), rec.get("tilt_v")
    cands = [x for x in (th, tv) if x == x]
    tilt = max((abs(x) for x in cands), default=float("nan"))
    # A rotated frame shifts horizontal and vertical references by the same angle,
    # because both rotate together. When the two disagree, the cause is perspective
    # convergence or simply a scene without orthogonal lines, and rotating to
    # "level" would make the frame worse. Only call it a rotation when they agree.
    conv = rec.get("converging_verticals", False)
    both = (th == th) and (tv == tv)
    agree = both and abs(th - tv) <= 0.60
    if ev < T["tilt_min_evidence"] or tilt != tilt:
        checks["tilt"] = ("PASS", "insufficient straight-line evidence")
    elif agree:
        rot = 0.5 * (th + tv)
        checks["tilt"] = (grade(abs(rot), T["tilt_good"], T["tilt_marginal"]),
                          f"frame rotated {rot:+.2f} deg (h {th:+.2f}, v {tv:+.2f} agree)")
        rec["rotation_deg"] = float(rot)
    elif tilt <= T["tilt_marginal"]:
        checks["tilt"] = ("PASS", f"h {th:+.2f} and v {tv:+.2f} disagree, so not a "
                                  f"rotation, and both are small")
    else:
        why = ("converging verticals from an upward camera angle, "
               f"lobes {rec.get('vertical_lobe_sep', 0):.1f} deg apart" if conv
               else "perspective or non-orthogonal lines in the scene")
        checks["tilt"] = ("FLAG", f"h {th:+.2f} and v {tv:+.2f} disagree: {why}. "
                                  f"Do not rotate; judge by eye.")

    dc = rec.get("dust_count", 0)
    checks["dust"] = ("FLAG" if dc >= 8 else "PASS", f"{dc} candidate blobs")

    verdict = "PASS"
    for v, _ in checks.values():
        verdict = worse(verdict, v)

    rec["checks"] = {k: {"verdict": v, "detail": d} for k, (v, d) in checks.items()}
    rec["verdict"] = verdict
    rec["fails"] = [k for k, (v, _) in checks.items() if v == "FAIL"]
    rec["flags"] = [k for k, (v, _) in checks.items() if v == "FLAG"]

    # How expensive is the fix? This matters more than the verdict itself, because
    # almost everything is repairable when the RAW still exists; what differs is
    # whether a human has to touch it.
    AUTOMATIC = {"color_space", "filename", "file_size", "tilt", "recompression"}
    RAW_REEXPORT = {"highlights", "shadows", "white_balance", "saturation",
                    "sharpening_halos", "noise_luma", "noise_chroma", "dust"}
    problems = set(rec["fails"])
    if not problems:
        cls = "none"
    elif problems <= AUTOMATIC:
        cls = "automatic"
    elif problems <= (AUTOMATIC | RAW_REEXPORT):
        cls = "raw_reexport"
    elif problems <= (AUTOMATIC | RAW_REEXPORT | {"acuity"}):
        cls = "resize_or_reexport"
    else:
        cls = "unfixable"
    rec["repair_class"] = cls

    # repair plan
    repairs = []
    if checks["color_space"][0] != "PASS":
        repairs.append("convert to sRGB and embed the sRGB IEC61966-2.1 profile")
    if a == a and a > T["acuity_good"]:
        factor = T["acuity_target_after_resize"] / a
        new_mp = mp * factor * factor
        if new_mp >= T["mp_min"]:
            if fc == fc and fc < T["focus_cov_marginal"]:
                repairs.append(
                    f"do NOT resize to fix this: only {fc*100:.0f}% of the frame is near peak "
                    f"sharpness, so the problem is depth of field, not per-pixel acuity")
            else:
                repairs.append(
                    f"resize to {factor*100:.0f}% linear ({new_mp:.1f} MP) to bring the "
                    f"sharpest edges to ~{T['acuity_target_after_resize']} px rise")
        else:
            repairs.append("too soft to rescue: the resize needed would drop it under 4 MP")
    if checks["dust"][0] != "PASS":
        repairs.append(f"spot-heal {dc} blobs at the listed coordinates")
    if checks["tilt"][0] != "PASS":
        if "rotation_deg" in rec:
            repairs.append(f"rotate {-rec['rotation_deg']:+.2f} deg to level")
        else:
            repairs.append("review tilt by eye: the horizontal and vertical references "
                           "disagree, so this is perspective, not a rotated frame")
    if checks["highlights"][0] != "PASS":
        repairs.append("recover highlights from RAW, reduce exposure or reduce whites")
    if checks["white_balance"][0] != "PASS":
        repairs.append("correct white balance from RAW")
    if checks["saturation"][0] != "PASS":
        repairs.append("reduce saturation or vibrance until no channel clips")
    if checks["sharpening_halos"][0] != "PASS":
        repairs.append("reduce output sharpening amount or radius")
    if size > T["bytes_warn"]:
        repairs.append("reduce JPEG quality a step or downsize to gain file-size headroom")
    rec["repairs"] = repairs
    return rec


# ---------------------------------------------------------------------------
# Driver
# ---------------------------------------------------------------------------
def process(path: str, exif: dict, out_dir: str, derivatives=True) -> dict:
    name = os.path.basename(path)
    rgb, icc, converted = load_rgb(path)
    h, w = rgb.shape[:2]
    gray = luma(rgb)

    rec = dict(
        filename=name,
        width=w,
        height=h,
        megapixels=w * h / 1e6,
        bytes=os.path.getsize(path),
        icc=icc,
        icc_converted=converted,
        exif_colorspace=exif.get("ColorSpace"),
        camera=exif.get("Model"),
        lens=exif.get("LensID") or exif.get("LensModel"),
        focal=exif.get("FocalLength"),
        fnumber=exif.get("FNumber"),
        shutter=exif.get("ExposureTime"),
        iso=exif.get("ISO"),
        datetime=exif.get("DateTimeOriginal"),
        gps=(exif.get("GPSLatitude"), exif.get("GPSLongitude")),
        software=exif.get("Software"),
        jpeg_quality=jpeg_quality(path),
    )

    std, acut, tmean, grad, sharp_idx = tile_stats(gray)
    rec.update(edge_metrics(gray, rgb))
    rec.update(focus_coverage(std, sharp_idx, grad))
    rec.update(noise_metrics(rgb, gray, std, tmean))
    rec.update(exposure_metrics(rgb))
    rec.update(colour_metrics(rgb))
    rec["blockiness"] = blockiness(gray)
    rec.update(tilt_metrics(gray))
    rec.update(dust_metrics(gray))
    rec["dhash"] = dhash(ndimage.zoom(gray, 256.0 / max(h, w), order=1))

    if derivatives:
        base = os.path.splitext(name)[0]
        im = Image.fromarray(rgb)
        pv = im.copy()
        pv.thumbnail((1400, 1400), Image.LANCZOS)
        pv.save(os.path.join(out_dir, "preview", base + ".jpg"), quality=82)
        # 100% crop centered on the sharpest tile, and one on the frame center
        mask = (std > 6.0) & (grad > 1.2)
        ty, tx = np.unravel_index(np.argmax(np.where(mask, sharp_idx * grad, -1.0)), sharp_idx.shape)
        for tag, (cy, cx) in (("sharpest", (ty * 64 + 32, tx * 64 + 32)), ("center", (h // 2, w // 2))):
            y0 = int(np.clip(cy - 400, 0, max(0, h - 800)))
            x0 = int(np.clip(cx - 400, 0, max(0, w - 800)))
            im.crop((x0, y0, x0 + 800, y0 + 800)).save(
                os.path.join(out_dir, "crops", f"{base}_{tag}.jpg"), quality=92)
        rec["crop_sharpest_xy"] = [int(tx * 64 + 32), int(ty * 64 + 32)]

    return assess(rec)


def cluster_dupes(recs: list[dict]) -> None:
    import datetime as dt

    def ts(r):
        s = r.get("datetime")
        try:
            return dt.datetime.strptime(str(s)[:19], "%Y:%m:%d %H:%M:%S")
        except Exception:
            return None

    n = len(recs)
    parent = list(range(n))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    def union(i, j):
        a, b = find(i), find(j)
        if a != b:
            parent[max(a, b)] = min(a, b)

    # 1. consecutive frames closer together in time than the gap are one scene
    order = sorted(range(n), key=lambda i: (ts(recs[i]) or dt.datetime.min, recs[i]["filename"]))
    for a, b in zip(order, order[1:]):
        ta, tb = ts(recs[a]), ts(recs[b])
        if ta and tb and abs((tb - ta).total_seconds()) <= T["scene_gap_seconds"]:
            union(a, b)

    # 2. merge visually near-identical frames even across a longer pause
    for i in range(n):
        for j in range(i + 1, n):
            ham = bin(recs[i]["dhash"] ^ recs[j]["dhash"]).count("1")
            ti, tj = ts(recs[i]), ts(recs[j])
            gap = abs((ti - tj).total_seconds()) if ti and tj else 1e9
            if ham <= T["dupe_hamming"] and gap <= T["dupe_seconds"]:
                union(i, j)

    groups = {}
    for i, r in enumerate(recs):
        groups.setdefault(find(i), []).append(i)
    ordered = sorted(groups.values(), key=lambda m: min(ts(recs[i]) or dt.datetime.min for i in m))
    for gid, members in enumerate(ordered, start=1):
        for i in members:
            recs[i]["scene"] = gid
            recs[i]["scene_size"] = len(members)
            recs[i]["over_variation_cap"] = len(members) > T["variations_per_scene"]


def _one(job):
    """One file, in a worker process. Never raises: a crash on one frame must not
    take down the batch."""
    path, exif, out, deriv = job
    try:
        return process(path, exif, out, derivatives=deriv)
    except Exception as exc:
        import traceback
        traceback.print_exc()
        return dict(filename=os.path.basename(path), verdict="ERROR", error=str(exc))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--no-derivatives", action="store_true")
    ap.add_argument("--include", default="",
                    help="text file of filenames, one per line, to scan instead of the "
                         "whole --src folder. Cheap EXIF triage can eliminate most of a "
                         "large folder before any pixel is decoded; this scans only what "
                         "survived that.")
    ap.add_argument("--jobs", type=int, default=2,
                    help="parallel worker processes. Each holds one full-res frame in "
                         "memory and saturates a core. DO NOT raise this above 2 unless "
                         "the user has said, for this run, that they are away from the "
                         "machine: 8 workers on 522 files froze the PC on 2026-11-13.")
    args = ap.parse_args()

    if args.jobs > 2:
        print(f"WARNING: --jobs {args.jobs} will saturate the machine. "
              f"2 is the sanctioned maximum unless the user is away from it.", flush=True)

    os.makedirs(os.path.join(args.out, "preview"), exist_ok=True)
    os.makedirs(os.path.join(args.out, "crops"), exist_ok=True)

    if args.include:
        with open(args.include, encoding="utf-8") as fh:
            wanted = [ln.strip() for ln in fh if ln.strip()]
        missing = [n for n in wanted
                   if not os.path.exists(os.path.join(args.src, n))]
        if missing:
            raise SystemExit(f"--include lists {len(missing)} file(s) not in {args.src}: "
                             f"{missing[:5]}")
        names = sorted(wanted)
    else:
        names = sorted(f for f in os.listdir(args.src)
                       if f.lower().endswith((".jpg", ".jpeg")))
    if args.limit:
        names = names[: args.limit]
    exif = read_exif(args.src, names)

    jobs = [(os.path.join(args.src, n), exif.get(n, {}), args.out,
             not args.no_derivatives) for n in names]
    recs = []
    if args.jobs > 1:
        from concurrent.futures import ProcessPoolExecutor, as_completed
        done = 0
        with ProcessPoolExecutor(max_workers=args.jobs) as pool:
            futs = {pool.submit(_one, j): j[0] for j in jobs}
            for fut in as_completed(futs):
                done += 1
                r = fut.result()
                print(f"[{done}/{len(jobs)}] {r['filename']} {r.get('verdict')}", flush=True)
                recs.append(r)
        recs.sort(key=lambda r: r["filename"])
    else:
        for i, j in enumerate(jobs, 1):
            print(f"[{i}/{len(jobs)}] {os.path.basename(j[0])}", flush=True)
            recs.append(_one(j))

    ok = [r for r in recs if r.get("verdict") != "ERROR"]
    cluster_dupes(ok)

    with open(os.path.join(args.out, "qc.json"), "w", encoding="utf-8") as fh:
        json.dump(dict(thresholds=T, files=recs), fh, indent=1, default=str)

    cols = ["filename", "verdict", "scene", "scene_size", "megapixels", "bytes", "icc",
            "acuity_p10", "focus_coverage", "noise_luma", "noise_chroma", "clip_high",
            "clip_low", "cast", "oversat", "ca_px", "halo", "blockiness", "tilt_h",
            "tilt_v", "tilt_evidence", "dust_count", "iso", "focal", "fnumber",
            "datetime", "fails", "flags"]
    import csv

    with open(os.path.join(args.out, "qc.csv"), "w", newline="", encoding="utf-8") as fh:
        wr = csv.writer(fh)
        wr.writerow(cols)
        for r in recs:
            wr.writerow([r.get(c) for c in cols])
    print("\nwrote", os.path.join(args.out, "qc.json"), "and qc.csv")


if __name__ == "__main__":
    main()
