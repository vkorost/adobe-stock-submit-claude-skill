# -*- coding: utf-8 -*-
"""What every harness check is worth, as data every consumer reads.

WHY THIS EXISTS
---------------
`batch_preflight.py` used to carry a private `SUPPRESSED` dict that silently dropped
results from checks known to be broken. That is the right behavior and the wrong shape:
a suppression nobody can see is indistinguishable from a bug, and the next session to
notice that `tilt` fires on 20 of 38 files will rebuild the same investigation from
scratch - which this project has already paid for twice.

So the status of each check lives here, with its evidence and its date, and the preflight
reads it. **A suppression must name what replaced it.** Suppressing `noise_luma` is
legitimate only because `noise_immerkaer.py` exists; a suppression with no replacement is
a check quietly switched off, and `--verify` refuses it.

THE CANARY IDEA, and why each entry names a fixture
---------------------------------------------------
A check marked broken that silently starts working again, or a check marked trusted that
silently stops, both look like nothing. Each entry therefore names a file with a known
answer. `tilt` is broken precisely because it calls a frame a -2.00 degree rotation and
that frame is level; if it ever stops saying that, this registry is out of date.

Fixtures live wherever the images live, which is deliberately NOT this repository - a
working folder that holds no images cannot accidentally publish one.

Usage:
  python harness/check_registry.py            # print the registry
  python harness/check_registry.py --verify   # refuse an inconsistent registry
"""
from __future__ import annotations

import argparse

TRUSTED = "trusted"      # believe the result
ADVISORY = "advisory"    # real signal, far too weak to gate on
BROKEN = "broken"        # the result is noise; do not report it as a finding
RETIRED = "retired"      # deliberately removed

REGISTRY = {
    # ---- believe these ----
    "resolution":      dict(status=TRUSTED, since="2026-11-10",
                            why="Adobe's published 4-100 MP limit. Arithmetic."),
    "file_size":       dict(status=TRUSTED, since="2026-11-10",
                            why="Adobe's published 45,000,000 byte ceiling. The preflight "
                                "checks the hard gate directly; qc.py's own flag is advisory "
                                "below it.",
                            fixture="batch02 a frame at 54,404,817 bytes, refused by the gate"),
    "color_space":    dict(status=TRUSTED, since="2026-11-10",
                            why="The ONLY condition ever seen that guarantees an Adobe "
                                "refusal. Verify three ways with exiftool, never with PIL, "
                                "which has reported a converted file as sRGB while its EXIF "
                                "still said Uncalibrated.",
                            fixture="one trip batch01 first export: 39 of 39 ProPhoto RGB"),
    "filename":        dict(status=TRUSTED, since="2026-11-10", why="30-char limit. Never bound; camera names run 12."),
    "acuity":          dict(status=TRUSTED, since="2026-11-13",
                            why="Grades acuity_p10, the sharpest decile, NOT acuity_median - "
                                "the median reads 0.3-0.5 px higher on the same file and "
                                "confusing them once cost a needless downsize."),
    "highlights":      dict(status=ADVISORY, since="2026-11-19",
                            why="2 refused against 1 accepted across all rounds. Three files "
                                "is not a rule. Promoting it would repeat the black-point error."),
    "dust":            dict(status=ADVISORY, since="2026-11-10", why="Never yet decided anything."),

    # ---- real but far too weak to gate on ----
    "sharpening_halos": dict(status=ADVISORY, since="2026-11-30",
                             why="AUC 0.34 pooled: refused frames carry LESS sharpening, not "
                                 "more. The sign is the opposite of the intuition."),
    "focus_coverage":  dict(status=ADVISORY, since="2026-11-19", why="AUC 0.51. Nothing."),

    # ---- do not report these as findings ----
    "white_balance":   dict(status=BROKEN, since="2026-11-13",
                            why="Reads the color of the least-saturated pixels, which on "
                                "warm limestone are genuinely warm. Fired on 52 of 172 "
                                "files in one batch, all of them correct. Capped at FLAG for "
                                "this reason and never a defect.",
                            replaced_by="the eye, on a 1:1 crop",
                            fixture="any warm-stone batch: 11 of 38 in batch03"),
    "tilt":            dict(status=BROKEN, since="2026-11-13",
                            why="Cannot separate rotation from perspective convergence where "
                                "a scene has no true verticals, which is every ruin. The "
                                "horizontal/vertical agreement test does not discriminate.",
                            replaced_by="look at the frame; straighten nothing without checking by eye",
                            fixture="a frame, called a genuine -2.00 deg rotation with both "
                                    "references agreeing. The frame is level."),
    "noise_luma":      dict(status=BROKEN, since="2026-11-13",
                            why="Selects measurement tiles by RAW standard deviation, which "
                                "includes the noise, so in a noisy frame it prefers the "
                                "noisiest tiles and then measures the JPEG quantisation floor.",
                            replaced_by="noise_immerkaer.py",
                            fixture="a frame at ISO 12800, scored 0.00. True flat-tile sigma 7.0."),
    "noise_chroma":    dict(status=BROKEN, since="2026-12-13",
                            why="Same estimator, same defect. Measured sigma 2.97 on "
                                "a frame where noise_immerkaer measures 0.19 and passes it - "
                                "a factor of fifteen.",
                            replaced_by="noise_immerkaer.py",
                            fixture="batch02 a frame: qc FAIL 2.97 vs immerkaer 0.19 PASS"),
    "dupe_hamming":    dict(status=BROKEN, since="2026-11-13",
                            why="On the 256-bit dHash two frames that are visibly the same "
                                "shot score 92, unrelated frames score 127, random is 128. "
                                "The threshold of 46 can NEVER fire.",
                            replaced_by="pick_best.py phase correlation, plus looking at a "
                                        "proof sheet",
                            fixture="any same-shot pair: scores 92, threshold 46"),

    # ---- removed on purpose ----
    "black_point":     dict(status=RETIRED, since="2026-11-30",
                            why="Lasted eleven days. AUC 0.48 pooled over 58 refusals against "
                                "128 acceptances, and the SIGN REVERSED within batch 07. The "
                                "round-3 figure recorded as 0.22 re-runs at 0.63. Removed "
                                "from qc.py; the autopsy sits where its threshold was.",
                            replaced_by="nothing. The effect was never real."),
    "iso_good":        dict(status=RETIRED, since="2026-11-17",
                            why="A stand-in for a blind noise estimator. Once grain could be "
                                "measured it was plainly costing clean files. ISO 2500 "
                                "measured luma 1.49 against a 3.00 fail mark on 2026-12-13.",
                            replaced_by="noise_immerkaer.py"),
    "face_scan":       dict(status=RETIRED, since="2026-11-13",
                            why="Haar cascades fire constantly on weathered stone: nine false "
                                "faces on one wall, fourteen on a single statue, and the only "
                                "true detection was a sculpted head.",
                            replaced_by="people_scan.py (YuNet), and measuring face height at "
                                        "1:1 - but see the band note below, which is NOT a threshold",
                            canary="round 5: a 22-25 px face drew a release demand while a "
                                   "~40 px face in the same batch was accepted"),
    # The face-height bands, stated at the strength they have after round 5, 2026-12-15.
    # They BOUND the question and they do NOT predict a file:
    #     12-20 px  distant beach crowd        accepted, no release
    #     22-25 px  two walkers at a temple     MODEL RELEASE MISSING  <-- smaller
    #     28-35 px  a crowded gateway frame     refused on IP
    #     ~40 px    a figure between columns    ACCEPTED               <-- larger
    #     80-110    anglers on a pier           held, never sent
    #     90-130    a palace gate crowd         refused on IP
    # The two middle rows go the WRONG WAY round. Of 42 frames shipped on one trip with
    # people in them, 26 are accepted against one refusal and one release demand.
    # MEASURE AND RECORD THE NUMBER, STATE THE RISK, AND PROMISE NOTHING. Promoting a
    # threshold on the middle of this table would repeat the black point exactly.
}

# What batch_preflight suppresses. Derived, never hand-maintained in two places.
SUPPRESSED = {k: v["why"] for k, v in REGISTRY.items()
              if v["status"] in (BROKEN, RETIRED)}
# file_size is checked directly by the gate, so qc.py's own advisory flag is noise there.
SUPPRESSED["file_size"] = "the gate checks Adobe's hard ceiling directly"


def verify():
    """A suppression with no replacement is a check quietly switched off."""
    problems = []
    for name, e in REGISTRY.items():
        if e["status"] not in (TRUSTED, ADVISORY, BROKEN, RETIRED):
            problems.append("%s: unknown status %r" % (name, e["status"]))
        if not e.get("why"):
            problems.append("%s: no evidence recorded" % name)
        if not e.get("since"):
            problems.append("%s: no date" % name)
        if e["status"] in (BROKEN, RETIRED) and not e.get("replaced_by"):
            problems.append("%s: %s but names no replacement. A suppression with no "
                            "replacement is a check switched off." % (name, e["status"]))
        if e["status"] == BROKEN and not e.get("fixture"):
            problems.append("%s: broken but names no fixture, so nobody can tell if it "
                            "silently starts working" % name)
    return problems


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--verify", action="store_true")
    a = ap.parse_args()
    order = [TRUSTED, ADVISORY, BROKEN, RETIRED]
    for st in order:
        names = [n for n, e in REGISTRY.items() if e["status"] == st]
        print("\n%s (%d)" % (st.upper(), len(names)))
        for n in sorted(names):
            e = REGISTRY[n]
            print("  %-18s since %s" % (n, e["since"]))
            print("     %s" % e["why"])
            if e.get("replaced_by"):
                print("     replaced by: %s" % e["replaced_by"])
            if e.get("fixture"):
                print("     canary: %s" % e["fixture"])
    problems = verify()
    print("\n%d checks registered, %d suppressed in the preflight"
          % (len(REGISTRY), len(SUPPRESSED)))
    if problems:
        print("\nREGISTRY IS INCONSISTENT:")
        for p in problems:
            print("   " + p)
        raise SystemExit(1)
    print("registry consistent: every suppression names a replacement")


if __name__ == "__main__":
    main()
