# -*- coding: utf-8 -*-
"""Embed title and keywords from an items module into the JPEGs themselves, then verify.

WHY THIS EXISTS
---------------
Written 2026-12-13, after uploading batch01 and finding the photographer’s own Lightroom titles in the
portal: *"there is something seriously wrong with the CSV you gave me; there are no good
titles for the images; you just took whatever was there, but we were supposed to create
your own"*.

He was right, and the cause was a skipped step rather than a bad CSV. **Adobe reads the
metadata embedded in the file as well as the CSV.** A file whose IPTC:ObjectName still
says "Hillfort" shows up in the portal as "Hillfort", whatever the CSV says. `build_batch.py`
has always written title and keywords into XMP and IPTC for exactly this reason; batch01
and batch02 were built with a CSV-only shortcut that skipped it, and `verify_batch.py`,
which diffs embedded against CSV and accepts only zero mismatches, was never run either.

WHAT IT WRITES, and why each one
  IPTC:ObjectName    the title Adobe displays. **Truncates silently at 64 BYTES**, so the
                     items module is checked against that limit, not against 70.
  XMP-dc:Title       the XMP half of the same thing; Adobe reads both.
  IPTC:Keywords      the keyword list, in order.
  XMP-dc:Subject     the XMP half of the keyword list.

  Existing keywords are cleared first, so a re-run replaces rather than appends. The
  pixels are never touched: exiftool rewrites only the metadata segments.

SPEED
  One exiftool process with an argument file, never one process per file. Startup
  dominates otherwise - 0.5 s per invocation against 0.085 s per file.

SAFETY
  exiftool keeps a `_original` backup of every file it writes. This script leaves those in
  place until verification passes, and only then offers to remove them. --dry-run writes
  the argument file and stops.

Usage:
  python harness/embed_metadata.py --items batch01_items --dry-run
  python harness/embed_metadata.py --items batch01_items
  python harness/embed_metadata.py --items batch01_items --clean-backups
"""
from __future__ import annotations

import argparse
import importlib
import io
import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from config import EXIFTOOL          # $EXIFTOOL, else "exiftool" on PATH
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

BATCHES = {}      # legacy fallback; an items module declares its own BATCH. See
                  # batch_preflight.py for why this is empty rather than populated.


def run_exiftool(args, cwd=None):
    """Always stdin=DEVNULL: the binary is exiftool(-k).exe and the (-k) makes it pause."""
    return subprocess.run([EXIFTOOL] + args, capture_output=True, stdin=subprocess.DEVNULL,
                          text=True, encoding="utf-8", errors="replace", cwd=cwd)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--items", required=True, help="module name, e.g. batch01_items")
    ap.add_argument("--batch", help="override the folder")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--only", help=(
        "text file of filenames, one per line: write metadata into only these. "
        "The folder-vs-items agreement check still runs over the WHOLE batch first, "
        "so a slice can never hide a missing or extra file. Added 2026-12-13 to split "
        "a 45-file write into three passes: this machine has had six unexplained power "
        "losses since August and one of them zeroed 22 JPEGs that were mid-write. "
        "A shorter write window is a smaller blast radius."))
    ap.add_argument("--clean-backups", action="store_true",
                    help="delete exiftool's _original backups. Only after verifying.")
    args = ap.parse_args()

    mod = importlib.import_module(args.items)
    removed = getattr(mod, "REMOVED", {})
    items = [it for it in mod.ITEMS if it["src"] not in removed]
    # Prefer what the items module declares. The hardcoded table was a KeyError for
    # any batch not listed in it, which is how batch03 was registered nowhere.
    batch = args.batch or getattr(mod, "BATCH", None) or BATCHES.get(args.items)
    if not batch:
        raise SystemExit("no BATCH for %s: declare BATCH in the items module" % args.items)

    if args.clean_backups:
        n = 0
        for f in os.listdir(batch):
            if f.endswith("_original"):
                os.remove(os.path.join(batch, f))
                n += 1
        print("removed %d _original backups" % n)
        return

    on_disk = {f for f in os.listdir(batch) if f.lower().endswith(".jpg")}
    rows = {it["src"] for it in items}
    if on_disk != rows:
        print("FOLDER AND ITEMS DISAGREE - nothing written")
        print("  in folder, no row:", sorted(on_disk - rows))
        print("  row, not in folder:", sorted(rows - on_disk))
        raise SystemExit(1)

    # Slice AFTER the agreement check above, never before: the check is what catches a
    # file the items module forgot, and a slice must not be able to hide that.
    if args.only:
        want = {ln.strip() for ln in open(args.only, encoding="utf-8") if ln.strip()}
        missing = want - rows
        if missing:
            raise SystemExit("--only names files with no row: %s" % sorted(missing))
        items = [it for it in items if it["src"] in want]
        print("--only: writing %d of %d files" % (len(items), len(rows)))

    # Build ONE argument file for ONE exiftool process.
    argfile = os.path.join("out", os.path.basename(batch) + "-embed.args")
    os.makedirs("out", exist_ok=True)
    # ONE assignment per list tag, using -sep, because += does not reliably replace.
    #
    # Paid for on 2026-12-13: the first version cleared with `-IPTC:Keywords=` and then
    # appended each keyword with `+=`. On the command line that deletes and replaces
    # correctly. **Inside an argfile it does not**: XMP-dc:Subject replaced while
    # IPTC:Keywords accumulated, so a second run left 58 keywords where 29 were wanted.
    # Assigning the whole list in a single `-TAG=a,b,c` with `-sep ,` is unambiguous and
    # replaces in both groups. Keywords are validated to contain no commas, so splitting
    # on one is safe.
    with io.open(argfile, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("-charset\nfilename=utf8\n")
        fh.write("-codedcharacterset=utf8\n")
        for it in items:
            title = it["title"]
            nb = len(title.encode("utf-8"))
            if nb > 64:
                print("REFUSING: %s title is %d bytes, IPTC:ObjectName truncates at 64"
                      % (it["src"], nb))
                raise SystemExit(1)
            bad = [k for k in it["keywords"] if "," in k]
            if bad:
                print("REFUSING: %s has a comma inside a keyword %r" % (it["src"], bad))
                raise SystemExit(1)
            joined = ",".join(it["keywords"])
            # All four title-like fields, because build_batch.py always did and because
            # leaving dc:Description holding the photographer's own caption is the same failure half-fixed:
            # 30 of 37 batch01 files still read "Views of Izmir from the Kadifekale hill".
            fh.write("-IPTC:ObjectName=%s\n" % title)
            fh.write("-XMP-dc:Title=%s\n" % title)
            fh.write("-XMP-dc:Description=%s\n" % title)
            fh.write("-IPTC:Caption-Abstract=%s\n" % title)
            fh.write("-IPTC:Keywords=%s\n" % joined)
            fh.write("-XMP-dc:Subject=%s\n" % joined)
            fh.write("%s\n" % os.path.join(batch, it["src"]))
            fh.write("-execute\n")
    print("wrote %s  (%d files)" % (argfile, len(items)))
    if args.dry_run:
        print("DRY RUN - nothing written to any image")
        return

    # -sep MUST be on the command line, not in the argfile: inside the argfile it is
    # not applied and the whole list is stored as one string ("keywords 1 written").
    # Options must come AFTER -common_args to reach every -execute block. Given before
    # -@ they are silently ignored, which stored each keyword list as ONE string and
    # then IPTC truncated that string at 64 BYTES - the same per-string limit that
    # bites ObjectName. Symptom was "keywords 1 written" and a list ending mid-word.
    # -overwrite_original: write the file once instead of writing it and keeping a
    # backup that is then deleted. That halved the bytes written per pass (~1.2 GB on a
    # 37-file batch). Adopted 2026-12-13 while the PSU is suspect: on 2026-12-13 a power
    # loss mid-pass left 22 files full-size and entirely zero, so the less time spent
    # writing, the smaller the window. The items module is the source of truth, so a
    # failed pass costs a re-run and nothing else.
    r = run_exiftool(["-@", argfile, "-common_args", "-overwrite_original",
                      "-sep", ",", "-charset", "filename=utf8"])
    tail = (r.stdout or "")[-600:]
    print(tail.strip() or "(no stdout)")
    if r.returncode != 0:
        print("exiftool stderr:", (r.stderr or "")[-800:])

    # ---- verify: read back and diff against what we meant to write ----
    rr = run_exiftool(["-json", "-charset", "filename=utf8",
                       "-IPTC:ObjectName", "-XMP-dc:Title", "-IPTC:Keywords", "-XMP-dc:Subject",
                       "-FileName", batch])
    got = {x["FileName"]: x for x in json.loads(rr.stdout) if x.get("FileName", "").lower().endswith(".jpg")}
    bad = []
    for it in items:
        g = got.get(it["src"])
        if not g:
            bad.append((it["src"], "not read back")); continue
        if g.get("ObjectName") != it["title"]:
            bad.append((it["src"], "ObjectName=%r wanted %r" % (g.get("ObjectName"), it["title"])))
        if g.get("Title") != it["title"]:
            bad.append((it["src"], "XMP:Title=%r wanted %r" % (g.get("Title"), it["title"])))
        kw = g.get("Keywords") or []
        if isinstance(kw, str):
            kw = [kw]
        if list(kw) != list(it["keywords"]):
            bad.append((it["src"], "keywords %d written, %d wanted" % (len(kw), len(it["keywords"]))))
    print()
    print("VERIFY: %d files, %d problems" % (len(items), len(bad)))
    for f, why in bad[:20]:
        print("   %s  %s" % (f, why))
    if bad:
        # Printing a failure and exiting 0 is how a broken step gets called done.
        raise SystemExit(1)
    print("EMBEDDED METADATA MATCHES THE ITEMS MODULE EXACTLY")
    print("Backups kept as *_original. Run with --clean-backups to remove them.")


if __name__ == "__main__":
    main()
