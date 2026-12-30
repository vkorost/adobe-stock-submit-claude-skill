# -*- coding: utf-8 -*-
"""How much of Adobe's quality verdict is reproducible, and how much is a coin flip.

THE QUESTION
------------
the contributor, 2026-11-30: *"Is there a particular randomness in some of those decisions made
by moderators? How would you estimate that appearance of randomness?"*

"It feels random" is not measurable. This is, because the archive contains the right
experiment by accident: **bursts of consecutive frames of one scene, seconds apart, where
the subject, the light, the lens and the moment are held fixed.** If two such frames go
opposite ways, the difference is not in the files. That is a test-retest measurement of
the moderator, and it is the only one available, since Adobe will not re-judge a file on
request.

THE ESTIMATOR
-------------
Group every decided file into scenes by capture-time gap, the project's own 330 s rule,
then look at every within-scene PAIR:

    concordant   both accepted, or both refused
    discordant   one of each

Then ask what the discordant rate WOULD be if the verdict had nothing to do with the
scene. That is not a formula, it is a permutation: shuffle the verdicts across files
2000 times and recount. The ratio is the answer.

    randomness = observed discordance / discordance when verdicts are shuffled

    0.0   a scene always lands as a unit, the verdict is fully a property of the subject
    1.0   knowing one frame's verdict tells you nothing about its twin, pure coin flip

Two refinements matter and both reduce the number honestly:

  * **Shuffle within site, not globally.** A global shuffle destroys the site structure
    too, so it would credit "site A does better than site B" as predictive power at
    the scene level, which it is not. Both nulls are reported.
  * **Drop the IP, similar-content and non-compliant refusals.** Adobe's near-duplicate
    check is DESIGNED to accept one frame of a scene and refuse the rest, so it
    manufactures within-scene discordance that is systematic, not random. Counting it as
    randomness would be a straightforward error. Quality refusals only.

THREE TESTS, BECAUSE ONE WOULD NOT BE ENOUGH
-------------------------------------------
A high discordance rate has innocent explanations, and each has to be ruled out:

  1. **Concordance.** The estimator above.
  2. **Position in the burst.** A human doing informal de-duplication would accept the
     first frame of a scene and refuse the rest, which produces discordance that is
     systematic. If the 1st, 2nd and 3rd frames are refused at the same rate, that is
     not what is happening.
  3. **A sign test on the disagreeing pairs.** When two twins go opposite ways, does the
     refused one carry the weak pooled signal - softer, busier, grainier? If the answer
     is 50%, the weak signal is not what decided them.

RESULT, 2026-11-30, 186 files
-----------------------------
    within-scene pairs          316, of which 91 discordant   29%
    shuffled within site        91 expected                   29%
    RANDOMNESS                  1.00
    robustness                  0.90 to 1.22 across every cut tried
    position in burst           1st 30%, 2nd 28%, 3rd+ 31%    no effect
    sign test on 40 pairs       every metric 35% to 58%       coin

**Once you know where a picture was taken, nothing measurable here predicts whether it
will be accepted.** Not the scene, not the neighbouring frame's verdict, not any number
qc.py produces.

WHAT IT CANNOT DO
-----------------
It cannot separate "the moderator flipped a coin" from "the moderator saw something real
in one frame and not its neighbour at 1:1". Both produce discordance. The number is an
upper bound on reproducibility loss, not a verdict on anybody's competence. A reviewer
looking at 100 frames of weathered stone has a hard job and is not being accused of
anything here.
"""
from __future__ import annotations

import argparse
import json
import os
import random
import sys
from collections import Counter, defaultdict
from datetime import datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GAP = 330          # seconds, the scene rule this package uses
TRIALS = 2000
_ARGS = {}         # filled by main(), read by the sign test


def load(qc_paths, verdicts_path, sites_path=None):
    """filename stem -> (capture time, site, batch, verdict) for every decided file.

    THREE INPUTS, ALL YOURS TO SUPPLY. None of them ships with this package.

      qc_paths      one or more qc.json files, for the capture time of each frame
      verdicts_path a JSON object whose keys are "accepted_<cause>" / "refused_<cause>"
                    and whose values are lists of filenames. See
                    examples/verdicts_template.json.
      sites_path    OPTIONAL JSON mapping "filename-stem" -> "site name". **Supply it if
                    you possibly can.** The within-site null is the whole point of this
                    instrument: shuffling across everything credits "site A does better
                    than site B" as scene-level prediction, which inflates the result.
                    Without it every file is treated as one site and the number you get
                    is an UPPER bound, not the measurement.
    """
    site = {}
    if sites_path and os.path.exists(sites_path):
        site = {os.path.splitext(k)[0]: v
                for k, v in json.load(open(sites_path, encoding="utf-8")).items()}

    v = json.load(open(verdicts_path, encoding="utf-8"))
    verdict = {}
    for k, lst in v.items():
        if k.startswith("refused_"):
            for n in lst:
                verdict[n] = k.split("_")[1]
        elif k.startswith("accepted_"):
            for n in lst:
                verdict[n] = "acc"

    out = {}
    for b, p in enumerate(qc_paths):
        for f in json.load(open(p, encoding="utf-8"))["files"]:
            n = os.path.splitext(f["filename"])[0]
            if n not in verdict:
                continue
            dt = f.get("datetime")
            if not dt:
                continue
            try:
                t = datetime.strptime(dt[:19], "%Y:%m:%d %H:%M:%S")
            except ValueError:
                try:
                    t = datetime.strptime(dt[:19], "%Y-%m-%d %H:%M:%S")
                except ValueError:
                    continue
            out[n] = (t, site.get(n, "?"), b, verdict[n])
    return out


def scenes(rec, gap=GAP):
    """Consecutive frames with no gap longer than `gap` are one scene."""
    order = sorted(rec, key=lambda n: rec[n][0])
    out, cur, last = [], [], None
    for n in order:
        t = rec[n][0]
        if last is not None and (t - last).total_seconds() > gap:
            out.append(cur)
            cur = []
        cur.append(n)
        last = t
    if cur:
        out.append(cur)
    return out


def pairs_of(groups, keep):
    """Every within-scene pair of files that are in `keep`, as index pairs."""
    out = []
    for g in groups:
        members = [n for n in g if n in keep]
        for i in range(len(members)):
            for j in range(i + 1, len(members)):
                out.append((members[i], members[j]))
    return out


def discord(pairs, label):
    return sum(1 for a, b in pairs if label[a] != label[b])


def main():
    ap = argparse.ArgumentParser(
        description="How reproducible is a quality verdict? Measures within-scene "
                    "agreement against a shuffled null. See the module docstring.")
    ap.add_argument("--qc", nargs="+", required=True,
                    help="one or more qc.json files covering the decided batches")
    ap.add_argument("--verdicts", required=True,
                    help='JSON: {"accepted_x": [...], "refused_y": [...]}')
    ap.add_argument("--sites", default=None,
                    help="JSON mapping filename -> site name. Strongly recommended; "
                         "without it the result is an upper bound.")
    ap.add_argument("--noise", default=None,
                    help="optional noise.json, to include grain in the sign test")
    a = ap.parse_args()

    if not a.sites:
        print("NOTE: no --sites given, so the within-site null collapses to a global "
              "shuffle.\n      The randomness figure below is an UPPER BOUND.\n")

    rec = load(a.qc, a.verdicts, a.sites)
    if not rec:
        raise SystemExit("no decided files matched between --qc and --verdicts. Check "
                         "that the verdict lists use the same filenames as qc.json.")
    _ARGS.update(qc=a.qc, noise=a.noise)
    # Quality question only: accepted vs refused-on-quality. See the docstring.
    keep = {n: (rec[n][3] == "tech") for n in rec if rec[n][3] in ("acc", "tech")}
    groups = scenes(rec)
    prs = pairs_of(groups, keep)

    sizes = Counter(len([n for n in g if n in keep]) for g in groups)
    nref = sum(keep.values())
    print("WITHIN-SCENE AGREEMENT, accepted vs refused-on-quality")
    print("-" * 66)
    print(f"files in play          {len(keep)}  ({nref} refused, {len(keep)-nref} accepted)")
    print(f"scenes                 {sum(1 for g in groups if len([n for n in g if n in keep]) >= 2)}"
          f" with 2 or more, {sum(v for k, v in sizes.items() if k == 1)} singletons")
    print(f"within-scene pairs     {len(prs)}")
    if not prs:
        return

    d = discord(prs, keep)
    print(f"\nobserved discordant    {d} of {len(prs)}  = {100*d/len(prs):.0f}%")

    names = list(keep)
    labels = [keep[n] for n in names]

    def permute(within_site):
        rnd = random.Random(0)
        outs = []
        buckets = defaultdict(list)
        for i, n in enumerate(names):
            buckets[rec[n][1] if within_site else "*"].append(i)
        for _ in range(TRIALS):
            lab = list(labels)
            for idxs in buckets.values():
                vals = [lab[i] for i in idxs]
                rnd.shuffle(vals)
                for i, vv in zip(idxs, vals):
                    lab[i] = vv
            m = dict(zip(names, lab))
            outs.append(discord(prs, m))
        outs.sort()
        return outs[TRIALS // 2], outs[int(0.05 * TRIALS)], outs[int(0.95 * TRIALS)]

    for within_site, title in ((False, "verdicts shuffled across everything"),
                               (True, "verdicts shuffled WITHIN each site")):
        med, lo, hi = permute(within_site)
        frac = d / med if med else float("nan")
        print(f"\n{title}")
        print(f"  expected discordant  {med} of {len(prs)}  = {100*med/len(prs):.0f}%"
              f"   (90% range {lo} to {hi})")
        print(f"  RANDOMNESS           {frac:.2f}   "
              f"({'inside' if lo <= d <= hi else 'OUTSIDE'} the shuffled range)")

    # Tightest pairs: same scene AND under 60 s apart.
    tight = [(a, b) for a, b in prs
             if abs((rec[a][0] - rec[b][0]).total_seconds()) <= 60]
    if tight:
        dt_ = discord(tight, keep)
        print(f"\nPairs under 60 s apart   {dt_} of {len(tight)} discordant"
              f"  = {100*dt_/len(tight):.0f}%")
        print("  These are the decisive ones: the same subject, the same light, the same")
        print("  lens, a minute apart. Any disagreement here is not in the file.")

    position_test(rec, groups, keep)

    qc, grain = {}, {}
    for fp in _ARGS.get("qc", []):
        if os.path.exists(fp):
            for f in json.load(open(fp, encoding="utf-8"))["files"]:
                qc[os.path.splitext(f["filename"])[0]] = f
    np_ = _ARGS.get("noise") or ""
    if np_ and os.path.exists(np_):
        for r in json.load(open(np_, encoding="utf-8")):
            grain[os.path.splitext(r["filename"])[0]] = r["sigma_luma"]
    if qc:
        sign_test(rec, groups, keep, qc, grain)


def position_test(rec, groups, keep):
    """Would informal de-duplication explain the disagreements? Test the burst order."""
    import random
    from collections import defaultdict
    pos = defaultdict(lambda: [0, 0])
    ordered = []
    for g in groups:
        m = [n for n in sorted(g, key=lambda x: rec[x][0]) if n in keep]
        if len(m) < 2:
            continue
        ordered.append(m)
        for i, n in enumerate(m):
            b = "1st" if i == 0 else ("2nd" if i == 1 else "3rd+")
            pos[b][1] += 1
            pos[b][0] += keep[n]
    print("\nPOSITION IN THE BURST, which is what informal de-duplication would look like")
    print("-" * 66)
    for b in ("1st", "2nd", "3rd+"):
        r, t = pos[b]
        if t:
            print(f"   {b:5s} {r:>3} of {t:>3} refused = {100*r/t:>3.0f}%")
    rnd = random.Random(0)
    outs = []
    for _ in range(4000):
        r = t = 0
        for m in ordered:
            v = [keep[n] for n in m]
            rnd.shuffle(v)
            r += v[0]
            t += 1
        outs.append(r / t)
    outs.sort()
    obs = pos["1st"][0] / pos["1st"][1]
    inside = outs[200] <= obs <= outs[3800]
    print(f"   if order were irrelevant the 1st-frame rate would be {outs[2000]:.2f} "
          f"(90% {outs[200]:.2f}-{outs[3800]:.2f}); observed {obs:.2f}")
    print(f"   -> {'NO position effect: this is not hidden de-duplication' if inside else 'POSITION EFFECT'}")


def sign_test(rec, groups, keep, qc, grain):
    """When twins disagree, does the refused one carry the weak pooled signal?"""
    import math
    rows = []
    for g in groups:
        m = [n for n in sorted(g, key=lambda x: rec[x][0]) if n in keep]
        for i in range(len(m) - 1):
            a, b = m[i], m[i + 1]
            if keep[a] != keep[b]:
                rows.append((b, a) if keep[b] else (a, b))   # (refused, accepted)
    print(f"\nSIGN TEST on the {len(rows)} adjacent pairs that disagreed")
    print("-" * 66)
    print("   50% is a coin. The weak pooled signal says refused frames are softer,")
    print("   busier, grainier and less sharpened; does it hold pair by pair?")
    def val(n, m):
        return grain.get(n) if m == "grain" else qc[n].get(m)
    for metric, higher in (("acuity_p10", True), ("n_edges", True), ("iso", True),
                           ("focal", True), ("grain", True), ("halo", False),
                           ("luma_p01", True)):
        w = l = 0
        for ref, acc in rows:
            x, y = val(ref, metric), val(acc, metric)
            if x is None or y is None or x == y:
                continue
            hit = (x > y) if higher else (x < y)
            w += hit
            l += not hit
        n = w + l
        if not n:
            continue
        pv = sum(math.comb(n, k) for k in range(w, n + 1)) / 2 ** n
        print(f"   {metric:12s} {w:>3}/{n:<3} = {100*w/n:>3.0f}%   one-sided p={pv:.3f}")


if __name__ == "__main__":
    sys.exit(main())
