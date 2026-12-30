# -*- coding: utf-8 -*-
"""Ask whether any measured metric separates Adobe's refusals from its acceptances.

WHY THIS EXISTS
---------------
Three rounds in, the temptation after every bad round is to tighten a threshold. Round 3
is the round that made that dangerous: batch 04 lost 27 of 39 files, 22 of them on
quality, and **not one metric in qc.py separates those 22 from the 12 that survived**.
Tightening anything on that evidence would have thrown away good files to chase a signal
that is not there.

So this is the check to run BEFORE touching a threshold, and the answer it gives is
allowed to be "nothing separates them". That answer is a result, not a failure.

WHAT IT COMPUTES
----------------
For each metric, the area under the ROC curve between the two groups, which is just the
probability that a randomly chosen refused file scores higher than a randomly chosen
survivor:

    0.50   the metric knows nothing
    0.75   a weak signal, worth looking at with more files
    0.90   a real separator
    0.25   a real separator with the sign the other way round

AUC is used rather than a difference of means because it does not care about units or
outliers, and because with twenty-odd files per group a mean is moved by one frame.

READ THE SAMPLE SIZE BEFORE READING THE NUMBER. With 22 against 12, an AUC of 0.70 is
roughly what two identical groups produce by luck often enough not to act on. The column
is printed for exactly that reason.

Usage:
  python harness/separation.py --qc out/adobe-batch-04/qc.json --noise out/analysis/noise.json
  python harness/separation.py --qc ... --group-a-key refused_quality_batch04 \
      --verdicts out/analysis/verdicts_round3.json
"""
from __future__ import annotations

import argparse
import json
import os
import random
import statistics as st

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

METRICS = ["iso", "acuity_p10", "acuity_median", "halo", "halo_p90", "ca_px",
           "focus_coverage", "textured_frac", "clip_high", "clip_high_any", "clip_low",
           "luma_mean", "luma_p01", "luma_p99", "cast", "cast_a", "cast_b", "oversat",
           "chroma_mean", "blockiness", "megapixels", "bytes", "fnumber", "focal",
           "n_edges", "noise_luma", "noise_chroma", "noise_shadow", "peak_sharp_idx",
           "dust_count", "jpeg_quality"]


def auc(a, b):
    """P(a random value from a > a random value from b), ties counted as half."""
    if not a or not b:
        return None
    wins = sum((x > y) + 0.5 * (x == y) for x in a for y in b)
    return wins / (len(a) * len(b))


def null_band(na, nb, trials=2000, seed=0):
    """How far from 0.50 two IDENTICAL groups of this size wander, 5th to 95th centile.

    This is the whole point of the module. Without it an AUC of 0.70 on twelve files
    reads like a finding, and it is not one.
    """
    rnd = random.Random(seed)
    out = []
    for _ in range(trials):
        pool = [rnd.random() for _ in range(na + nb)]
        out.append(auc(pool[:na], pool[na:]))
    out.sort()
    return out[int(0.05 * trials)], out[int(0.95 * trials)]


def load_qc(paths):
    files = {}
    for p in paths:
        for f in json.load(open(p, encoding="utf-8"))["files"]:
            files[os.path.splitext(f["filename"])[0]] = f
    return files


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--qc", nargs="+", required=True)
    ap.add_argument("--noise", help="noise_immerkaer json, adds the working grain metric")
    ap.add_argument("--verdicts", required=True,
                    help='JSON: {"accepted_x": [...], "refused_y": [...]}. '
                         "See examples/verdicts_template.json.")
    ap.add_argument("--group-a-key", default=None,
                    help="which refused_* list is group A. Omitted, every refused_* list "
                         "is pooled, which is usually what you want on a first look.")
    ap.add_argument("--group-b", nargs="*", default=None,
                    help="explicit survivor stems; default is everything in the qc files "
                         "that is not in any refused_* list")
    args = ap.parse_args()

    qc = load_qc(args.qc)
    grain = {}
    if args.noise:
        for r in json.load(open(args.noise, encoding="utf-8")):
            grain[os.path.splitext(r["filename"])[0]] = r["sigma_luma"]

    v = json.load(open(args.verdicts, encoding="utf-8"))
    refused_keys = [k for k, val in v.items()
                    if k.startswith("refused_") and isinstance(val, list)]
    if args.group_a_key:
        if args.group_a_key not in v:
            raise SystemExit("--group-a-key %r is not in %s.\nKeys present: %s"
                             % (args.group_a_key, args.verdicts,
                                ", ".join(sorted(v)) or "(none)"))
        a_names = v[args.group_a_key]
    else:
        if not refused_keys:
            raise SystemExit("no refused_* list in %s, so there is nothing to separate. "
                             "See examples/verdicts_template.json." % args.verdicts)
        a_names = [n for k in refused_keys for n in v[k]]
        print("group A pooled from: %s" % ", ".join(sorted(refused_keys)))
    A = [n for n in a_names if n in qc]
    if args.group_b:
        B = [n for n in args.group_b if n in qc]
    else:
        refused = {n for k in refused_keys for n in v[k]}
        B = [n for n in qc if n not in refused]

    if len(A) < 2 or len(B) < 2:
        raise SystemExit(
            "not enough matched files to compare: %d refused and %d surviving appear in "
            "both the qc files and the verdicts.\nCheck that the verdict lists use the "
            "same filenames as qc.json (with or without the extension, consistently)."
            % (len(A), len(B)))

    def val(n, m):
        if m == "grain":
            return grain.get(n)
        try:
            return float(qc[n].get(m))
        except (TypeError, ValueError):
            return None

    lo, hi = null_band(len(A), len(B))
    print(f"\ngroup A ({args.group_a_key}): {len(A)} files")
    print(f"group B (survivors):          {len(B)} files")
    print(f"\nWith groups this size, two IDENTICAL populations give an AUC between "
          f"{lo:.2f} and {hi:.2f}\nnine times out of ten. Anything inside that band is "
          f"noise, however suggestive it looks.\n")

    rows = []
    for m in METRICS + (["grain"] if grain else []):
        a = [val(n, m) for n in A if val(n, m) is not None]
        b = [val(n, m) for n in B if val(n, m) is not None]
        s = auc(a, b)
        if s is None or len(set(a + b)) < 2:
            continue
        rows.append((abs(s - 0.5), s, m, st.median(a), st.median(b)))
    rows.sort(reverse=True)

    print(f"{'metric':17s}{'AUC':>6}{'':3}{'median A':>12}{'median B':>12}   verdict")
    for _, s, m, ma, mb in rows:
        out = "outside the null band" if (s < lo or s > hi) else "noise"
        print(f"{m:17s}{s:>6.2f}{'':3}{ma:>12.3f}{mb:>12.3f}   {out}")

    best = [r for r in rows if r[1] < lo or r[1] > hi]
    print()
    if not best:
        print("NOTHING SEPARATES THE TWO GROUPS. Do not tighten a threshold on this "
              "round;\nwhatever decided these files is not a quantity this harness "
              "measures.")
    else:
        print("Outside the null band: " + ", ".join(f"{m} ({s:.2f})" for _, s, m, _, _ in best))
        print("Confirm on the matched pairs before acting: find two frames of the SAME "
              "scene,\nminutes apart, that went opposite ways, and see whether the metric "
              "splits them too.")


if __name__ == "__main__":
    main()
