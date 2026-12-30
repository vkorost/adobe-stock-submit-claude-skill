# -*- coding: utf-8 -*-
"""Deterministic checks on titles and keywords, to catch weak metadata before upload.

WHY THIS EXISTS
---------------
the contributor, 2026-12-13: *"produce the checks that would lower the chances of me submitting
subpar work with poor titles and keywording"*.

WHAT IT CAN AND CANNOT CLAIM
  **No file in 348 has ever been refused for metadata.** So none of these thresholds is
  calibrated against Adobe verdicts, and none of them predicts acceptance. They enforce
  the house style and basic discoverability, nothing more. That is exactly why only
  mechanically exact conditions BLOCK and everything requiring judgment WARNs.

  A proper noun is never detected by capitalization: the first word of a title is always
  capitalized and "Doric" is not a name. A name here means one declared in the items
  module - a place or a named structure - which traces back to the photographer's own caption or to GPS.

WHAT IT FOUND THE DAY IT WAS WRITTEN, on metadata that had already passed every other check
  - 14 titles used "theatre" against a standing US-spelling rule, while **"theater"
    appeared in no keyword list at all**, so US buyers could not find them;
  - two titles were the same words reordered - "Rows of stone seating in the theater of
    the theater at X" and "Stone seating rows of the X theater" - which exact-match uniqueness
    passes and Adobe's similar-content check does not;
  - two files carried identical keyword sets;
  - "amphitheater" was keyworded on Greek theaters, which is not what they depict.

Usage:
  python harness/metadata_lint.py --items batch02_items
"""
from __future__ import annotations

import argparse
import importlib
import itertools
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

STOP = set("the of on in at a an and with its from above below into seen over under for".split())

# Never in a title or keyword. Each cost a file or is a standing rule.
BANNED = {
    "museum": "naming the institution lost all three Mont'e Prama frames",
    "collection": "same rule",
    "gallery": "same rule",
    "probably": "a hedge in metadata is irrelevant metadata",
    "possibly": "same",
    "maybe": "same",
    "in the style of": "Adobe's artist-name policy names this phrasing",
    "inspired by": "same",
}
# UK forms; the standing rule is US spelling everywhere.
UK = {"theatre": "theater", "colour": "color", "centre": "center", "metre": "meter",
      "harbour": "harbor", "amphitheatre": "amphitheater", "artefact": "artifact",
      "gray": "gray", "defense": "defense"}
# Words that describe a feeling rather than a depicted thing.
ASPIRATIONAL = {
    "serenity", "serene", "wanderlust", "majestic", "timeless", "stunning", "breathtaking",
    "iconic", "magical", "mystical", "dreamy", "tranquility", "tranquil", "peaceful",
    "spectacular", "awe", "inspiring", "unforgettable", "paradise", "idyllic", "romantic",
    "epic", "legendary", "mesmerizing", "picturesque", "charming", "enchanting",
}


def toks(t):
    return {re.sub(r"s$", "", w) for w in re.findall(r"[a-z]+", t.lower()) if w not in STOP}


def lint(items, declared_names):
    """Returns (blocking, advisory) lists of (check, file, detail)."""
    B, W = [], []
    nameset = {n.lower() for n in declared_names}

    for it in items:
        f, t, kws = it["src"], it["title"], it["keywords"]
        low = t.lower()
        kl = [k.lower() for k in kws]

        # --- BLOCK: exact, mechanical conditions ---
        for bad, why in BANNED.items():
            if bad in low or any(bad in k for k in kl):
                B.append(("banned term", f, "%r: %s" % (bad, why)))
        if not re.search(r"[A-Za-z]", t) or len(t.split()) < 4:
            B.append(("title too thin", f, "%r" % t))
        if not any(n in low for n in nameset):
            B.append(("title names no declared place", f, "%r" % t))
        content = toks(t) - {w for n in nameset for w in toks(n)}
        if len(content) < 2:
            B.append(("title is place only", f, "only %s outside the place name" % sorted(content)))
        if not (15 <= len(kws) <= 49):
            B.append(("keyword count outside 15-49", f, str(len(kws))))
        if len(set(kl)) != len(kl):
            B.append(("duplicate keywords", f, str(sorted({k for k in kl if kl.count(k) > 1}))))
        if any(ord(c) > 127 for c in t):
            B.append(("non-ASCII in title", f, "%r" % t))
        # orientation keyword must match the real shape
        if "horizontal" in kl and "vertical" in kl:
            B.append(("both orientations keyworded", f, ""))

        # --- WARN: judgment ---
        for uk, us in UK.items():
            if uk in low:
                W.append(("UK spelling in title", f, "%r -> %r" % (uk, us)))
        asp = sorted(set(kl) & ASPIRATIONAL)
        if asp:
            W.append(("aspirational keyword", f, str(asp)))
        if not (24 <= len(kws) <= 32):
            W.append(("keyword count outside 24-32", f, str(len(kws))))
        # the place should lead, because Adobe weights the first ten
        pos = next((i for i, k in enumerate(kl) if k in nameset), None)
        if pos is None:
            W.append(("declared place not in keywords", f, ""))
        elif pos >= 10:
            B.append(("place not in first ten keywords", f, "position %d" % (pos + 1)))
        elif pos >= 3:
            W.append(("place buried in keywords", f, "position %d" % (pos + 1)))
        # title's own content words should be findable
        miss = sorted(w for w in content if not any(w in k for k in kl))
        if len(content) and len(miss) / len(content) > 0.4:
            W.append(("title words absent from keywords", f, str(miss)))

    # --- pairwise ---
    for a, b in itertools.combinations(items, 2):
        ta, tb = toks(a["title"]), toks(b["title"])
        j = len(ta & tb) / len(ta | tb) if (ta | tb) else 0
        if j >= 1.0:
            B.append(("identical title word set", a["src"], "with %s" % b["src"]))
        elif j >= 0.75:
            W.append(("near-identical titles %.2f" % j, a["src"], "with %s" % b["src"]))
        ka, kb = set(k.lower() for k in a["keywords"]), set(k.lower() for k in b["keywords"])
        if ka == kb:
            B.append(("identical keyword set", a["src"], "with %s" % b["src"]))
        else:
            jk = len(ka & kb) / len(ka | kb)
            if jk >= 0.90:
                W.append(("keyword sets %.2f alike" % jk, a["src"], "with %s" % b["src"]))

    # --- boilerplate share across the batch ---
    n = len(items)
    freq = {}
    for it in items:
        for k in set(x.lower() for x in it["keywords"]):
            freq[k] = freq.get(k, 0) + 1
    common = {k for k, c in freq.items() if c >= 0.9 * n}
    for it in items:
        kl = [k.lower() for k in it["keywords"]]
        share = sum(1 for k in kl if k in common) / max(len(kl), 1)
        top10 = sum(1 for k in kl[:10] if k in common)
        if share > 0.70 or top10 > 6:
            W.append(("boilerplate keywords", it["src"],
                      "%.0f%% batch-wide, %d of first ten" % (share * 100, top10)))
    return B, W


def collect_names(mod, items):
    names = set()
    for it in items:
        for k in it["keywords"][:6]:
            if k and k[0].isupper():
                names.add(k)
    return names


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--items", required=True)
    a = ap.parse_args()
    mod = importlib.import_module(a.items)
    items = [it for it in mod.ITEMS if it["src"] not in getattr(mod, "REMOVED", {})]
    names = collect_names(mod, items)
    B, W = lint(items, names)
    print("METADATA LINT: %d items, %d declared names" % (len(items), len(names)))
    print()
    if B:
        print("BLOCKING (%d):" % len(B))
        for c, f, d in B:
            print("   %-34s %-14s %s" % (c, f, d))
    else:
        print("BLOCKING: none")
    print()
    if W:
        print("ADVISORY (%d):" % len(W))
        for c, f, d in W[:40]:
            print("   %-34s %-14s %s" % (c, f, d))
        if len(W) > 40:
            print("   ... %d more" % (len(W) - 40))
    else:
        print("ADVISORY: none")
    raise SystemExit(1 if B else 0)


if __name__ == "__main__":
    main()
