# -*- coding: utf-8 -*-
"""Write the Adobe upload CSV for any batch, and refuse to write a bad one.

Generic replacement for wt_batch01_csv.py and wt_batch02_csv.py, which were
near-identical copies differing only in two constants. The batch and the CSV name now come
from the items module itself, so adding a batch needs no edit here and no central registry
- which is how batch03 came to be registered nowhere.

It writes only if every row passes. A CSV written and later found wrong is worse than one
that refuses to be written, because the wrong one gets uploaded. Every check below has
cost this project something:

  title <= 64 BYTES      IPTC:ObjectName is a 64-byte field and exiftool truncates it
                         silently, so a longer title goes into the CSV whole and into the
                         file cut short
  no commas in a title   Adobe's own rule, and the CSV parser's
  titles unique          identical metadata across similar frames is itself a
                         similar-content trigger
  <= 49 keywords         no duplicates, none empty, no commas inside one
  folder <-> CSV         every row has a file and every file has a row, both directions

Usage:
  python harness/write_csv.py --items batch03_items
  python harness/write_csv.py --items batch03_items --check
"""
from __future__ import annotations

import argparse
import csv
import importlib
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

MAX_TITLE_BYTES = 64
MAX_KEYWORDS = 49
MAX_FILENAME = 30


def validate(items, batch):
    problems = []
    seen = {}
    on_disk = {f for f in os.listdir(batch) if f.lower().endswith(".jpg")}
    in_items = {it["src"] for it in items}
    for f in sorted(in_items - on_disk):
        problems.append("%s: row written but no such file" % f)
    for f in sorted(on_disk - in_items):
        problems.append("%s: file in the folder has no row" % f)

    for it in items:
        f, t, kws = it["src"], it["title"], it["keywords"]
        nb = len(t.encode("utf-8"))
        if nb > MAX_TITLE_BYTES:
            problems.append("%s: title %d bytes, limit %d -> %r" % (f, nb, MAX_TITLE_BYTES, t))
        if "," in t:
            problems.append("%s: title contains a comma" % f)
        if any(ord(c) > 127 for c in t):
            problems.append("%s: non-ASCII in title -> %r" % (f, t))
        if t in seen:
            problems.append("%s: title identical to %s" % (f, seen[t]))
        seen[t] = f
        if len(f) > MAX_FILENAME:
            problems.append("%s: filename %d chars, limit %d" % (f, len(f), MAX_FILENAME))
        if len(kws) > MAX_KEYWORDS:
            problems.append("%s: %d keywords, limit %d" % (f, len(kws), MAX_KEYWORDS))
        low = [k.lower() for k in kws]
        if len(set(low)) != len(low):
            problems.append("%s: duplicate keywords %s"
                            % (f, sorted({k for k in low if low.count(k) > 1})))
        for k in kws:
            if not k.strip():
                problems.append("%s: an empty keyword" % f)
            if "," in k:
                problems.append("%s: keyword contains a comma -> %r" % (f, k))
    return problems


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--items", required=True)
    ap.add_argument("--batch")
    ap.add_argument("--csv")
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()

    mod = importlib.import_module(a.items)
    batch = a.batch or getattr(mod, "BATCH", None)
    csv_name = a.csv or getattr(mod, "CSV_NAME", None)
    if not batch or not csv_name:
        raise SystemExit("declare BATCH and CSV_NAME in %s" % a.items)

    removed = getattr(mod, "REMOVED", {})
    items = [it for it in mod.ITEMS if it["src"] not in removed]

    problems = validate(items, batch)
    lens = [len(it["title"]) for it in items]
    kws = [len(it["keywords"]) for it in items]
    print("%d rows  (%d removed)" % (len(items), len(removed)))
    print("title length  %d..%d (limit %d bytes)" % (min(lens), max(lens), MAX_TITLE_BYTES))
    print("keyword count %d..%d (limit %d)" % (min(kws), max(kws), MAX_KEYWORDS))

    if problems:
        print("\n%d PROBLEM(S) - nothing written:" % len(problems))
        for p in problems:
            print("   " + p)
        raise SystemExit(1)
    print("\nall checks pass")
    if a.check:
        return

    out = os.path.join(batch, csv_name)
    with open(out, "w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh, quoting=csv.QUOTE_MINIMAL)
        w.writerow(["Filename", "Title", "Keywords", "Category", "Releases"])
        for it in sorted(items, key=lambda x: x["src"]):
            w.writerow([it["src"], it["title"], ", ".join(it["keywords"]),
                        it["category"], ""])
    print("wrote %s (%d bytes)" % (out, os.path.getsize(out)))


if __name__ == "__main__":
    main()
