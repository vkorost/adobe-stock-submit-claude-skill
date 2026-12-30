# -*- coding: utf-8 -*-
"""The gate. A batch is not ready until this says so.

WHY THIS EXISTS
---------------
Written 2026-12-13, after a batch reached the Adobe portal showing the photographer’s own Lightroom
titles: *"lets add a programmatic check as a part of the workflow so that no steps are
forgotten when batch is prepared"*.

**The failure it is built to prevent was not a wrong answer. It was a skipped step.**
The CSV was correct and validated; the metadata was never embedded in the files, and the
one instrument that diffs embedded against CSV was never run. Both instruments existed.
A checklist a person carries in their head is not a checklist.

HOW IT DECIDES, which is a deliberate ruling
  BLOCKING   anything measurable: color space, size, byte limits, CSV<->folder agreement,
             embedded<->CSV agreement, and whether each evidence artifact was actually
             produced and is not stale. A failure here means the batch is NOT ready and
             the script exits non-zero.
  ADVISORY   anything requiring judgment: people, near-duplicates, modern structures,
             subject strength. Reported for the owner's call; never blocks.

  The split matters. Blocking on advisories turns every warm-limestone white-balance flag
  into a stop, and this project has already learned that an instrument enforcing a rule
  nobody holds is a tax.

THE STALENESS CHECK IS NOT DECORATION
  On 2026-12-13 four files were repaired after qc.py had run, and qc.json went on
  reporting them as FAIL on file_size for the rest of the session. Evidence older than the
  thing it describes is not evidence.

  **It compares PIXELS, not timestamps.** The first version used modification time and
  immediately raised a false alarm: embedding metadata rewrites a JPEG's header and moves
  its mtime, while leaving every pixel alone, so a correct qc run looked stale. Staleness
  is therefore judged on what qc.py recorded about the image itself - its dimensions, and
  its size to within a megabyte - so a metadata write is ignored and a resize or re-encode
  is caught. The tolerance is deliberate and is the one soft edge in a blocking check:
  metadata costs kilobytes, a repair costs megabytes.

Usage:
  python harness/batch_preflight.py --items batch02_items
  python harness/batch_preflight.py --items batch02_items --verbose
"""
from __future__ import annotations

import argparse
import csv
import importlib
import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from config import EXIFTOOL          # $EXIFTOOL, else "exiftool" on PATH
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# Adobe's published limits. Not ours to move.
MAX_BYTES = 45_000_000
WARN_BYTES = 40_000_000
MIN_MP, MAX_MP = 4.0, 100.0
MAX_TITLE_BYTES = 64          # IPTC:ObjectName truncates here, silently
MAX_KEYWORDS = 49
MAX_FILENAME = 30

# Which checks to believe lives in ONE place, with its evidence, and every consumer reads
# it. A private suppression dict here was indistinguishable from a bug: the next session to
# notice tilt firing on 20 of 38 files would rebuild the same investigation from scratch.
try:
    from check_registry import SUPPRESSED, REGISTRY
except Exception:                                    # registry must never break the gate
    SUPPRESSED, REGISTRY = {}, {}

# LEGACY FALLBACK, deliberately empty. An items module declares its own BATCH, CSV_NAME
# and OUT, which is what fixed the real problem: a central registry here used to raise a
# bare KeyError on an unregistered batch, so a batch that existed, built and validated was
# simply invisible to the gate. Leave this empty and let the module speak for itself.
BATCHES = {}


class Report:
    def __init__(self):
        self.rows = []

    def add(self, blocking, name, ok, detail=""):
        self.rows.append((blocking, name, ok, detail))

    def block_failures(self):
        return [r for r in self.rows if r[0] and not r[2]]

    def advisories(self):
        return [r for r in self.rows if not r[0] and not r[2]]

    def show(self, verbose=False):
        print("%-6s %-34s %s" % ("", "check", "result"))
        print("-" * 78)
        for blocking, name, ok, detail in self.rows:
            kind = "BLOCK" if blocking else "warn"
            mark = "ok  " if ok else ("FAIL" if blocking else "note")
            if ok and not verbose:
                print("  %-4s %-34s ok" % (kind, name))
            else:
                print("  %-4s %-34s %s  %s" % (kind, name, mark, detail))


def exif(args):
    r = subprocess.run([EXIFTOOL] + args, capture_output=True, stdin=subprocess.DEVNULL,
                       text=True, encoding="utf-8", errors="replace")
    return r


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--items", required=True)
    ap.add_argument("--batch")
    ap.add_argument("--csv")
    ap.add_argument("--out")
    ap.add_argument("--verbose", action="store_true")
    a = ap.parse_args()

    mod = importlib.import_module(a.items)
    dflt = BATCHES.get(a.items, (None, None, None))
    batch = a.batch or getattr(mod, "BATCH", None) or dflt[0]
    csv_name = a.csv or getattr(mod, "CSV_NAME", None) or dflt[1]
    # The module declares where its evidence lives. Deriving it from the folder name
    # silently pointed at a directory that did not exist, so every evidence check
    # failed and a ready batch reported NOT READY - the same class of defect as the
    # hardcoded batch table.
    outdir = os.path.join("out", a.out or getattr(mod, "OUT", None) or dflt[2]
                          or os.path.basename(batch))

    removed = getattr(mod, "REMOVED", {})
    items = [it for it in mod.ITEMS if it["src"] not in removed]
    R = Report()

    print("BATCH PREFLIGHT")
    print("  folder   %s" % batch)
    print("  csv      %s" % csv_name)
    print("  evidence %s" % outdir)
    print("  items    %d (%d removed)" % (len(items), len(removed)))
    print()

    jpgs = sorted(f for f in os.listdir(batch) if f.lower().endswith(".jpg"))
    newest_img = max((os.path.getmtime(os.path.join(batch, f)) for f in jpgs), default=0)

    # ---------- 1. folder and CSV agree, both ways ----------
    csv_path = os.path.join(batch, csv_name)
    if not os.path.exists(csv_path):
        R.add(True, "csv exists", False, csv_path)
        rows = {}
    else:
        rows = {r["Filename"]: r for r in csv.DictReader(open(csv_path, encoding="utf-8"))}
        R.add(True, "csv exists", True)
        missing = sorted(set(rows) - set(jpgs))
        extra = sorted(set(jpgs) - set(rows))
        R.add(True, "csv rows <-> folder files", not (missing or extra),
              "rows with no file %s; files with no row %s" % (missing[:4], extra[:4]))

    itemsrc = {it["src"] for it in items}
    R.add(True, "items module <-> folder", itemsrc == set(jpgs),
          "only in items %s; only on disk %s" % (sorted(itemsrc - set(jpgs))[:4],
                                                 sorted(set(jpgs) - itemsrc)[:4]))

    # ---------- 2. no exiftool leftovers ----------
    # _exiftool_tmp means a write was interrupted and the file may be half-written.
    leftovers = [f for f in os.listdir(batch)
                 if f.endswith("_original") or f.endswith("_exiftool_tmp")]
    R.add(True, "no exiftool leftovers", not leftovers,
          "%d found: %s" % (len(leftovers), leftovers[:4]))

    # ---------- 3. read every file once ----------
    rr = exif(["-json", "-n", "-charset", "filename=utf8",
               "-FileName", "-FileSize#", "-ImageWidth", "-ImageHeight",
               "-ExifIFD:ColorSpace", "-ICC_Profile:ProfileDescription",
               "-GPSLatitude#", "-ISO", "-IPTC:ObjectName", "-IPTC:Keywords", batch])
    meta = {x["FileName"]: x for x in json.loads(rr.stdout)
            if str(x.get("FileName", "")).lower().endswith(".jpg")}
    R.add(True, "exiftool read all files", len(meta) == len(jpgs),
          "%d read of %d" % (len(meta), len(jpgs)))

    bad_cs = [f for f, x in meta.items()
              if x.get("ColorSpace") != 1 or "sRGB" not in str(x.get("ProfileDescription"))]
    R.add(True, "color space sRGB", not bad_cs, "%d not sRGB: %s" % (len(bad_cs), bad_cs[:4]))

    over = [(f, x["FileSize"]) for f, x in meta.items() if x.get("FileSize", 0) > MAX_BYTES]
    R.add(True, "file size <= 45,000,000", not over, "%s" % over[:4])

    warn = [(f, x["FileSize"]) for f, x in meta.items() if WARN_BYTES < x.get("FileSize", 0) <= MAX_BYTES]
    R.add(False, "file size headroom", not warn,
          "%d within 5 MB of the ceiling: %s" % (len(warn), [f for f, _ in warn][:5]))

    badmp = [f for f, x in meta.items()
             if not (MIN_MP <= x.get("ImageWidth", 0) * x.get("ImageHeight", 0) / 1e6 <= MAX_MP)]
    R.add(True, "resolution 4-100 MP", not badmp, "%s" % badmp[:4])

    badname = [f for f in jpgs if len(f) > MAX_FILENAME]
    R.add(True, "filename <= 30 chars", not badname, "%s" % badname[:4])

    nogps = [f for f, x in meta.items() if not x.get("GPSLatitude")]
    R.add(False, "GPS present", not nogps, "%d without GPS: %s" % (len(nogps), nogps[:4]))

    # ---------- 4. titles and keywords, as data ----------
    seen, dup_t, longt, commas, kwbad = {}, [], [], [], []
    for it in items:
        t = it["title"]
        if len(t.encode("utf-8")) > MAX_TITLE_BYTES:
            longt.append(it["src"])
        if "," in t:
            commas.append(it["src"])
        if t in seen:
            dup_t.append((it["src"], seen[t]))
        seen[t] = it["src"]
        kws = it["keywords"]
        if len(kws) > MAX_KEYWORDS or len(set(k.lower() for k in kws)) != len(kws) \
           or any(not k.strip() or "," in k for k in kws):
            kwbad.append(it["src"])
    R.add(True, "title <= 64 BYTES", not longt, "%s" % longt[:4])
    R.add(True, "title has no comma", not commas, "%s" % commas[:4])
    R.add(True, "titles unique", not dup_t, "%s" % dup_t[:3])
    R.add(True, "keywords valid", not kwbad, "%s" % kwbad[:4])

    # ---------- 5. THE ONE THAT WAS SKIPPED ----------
    mis_t = [f for f in jpgs
             if meta.get(f, {}).get("ObjectName") != (rows.get(f, {}).get("Title") if rows else None)]
    R.add(True, "embedded title == CSV title", not mis_t,
          "%d mismatch: %s" % (len(mis_t), mis_t[:4]))

    mis_k = []
    for f in jpgs:
        kw = meta.get(f, {}).get("Keywords") or []
        if isinstance(kw, str):
            kw = [kw]
        if ", ".join(kw) != (rows.get(f, {}).get("Keywords") or ""):
            mis_k.append(f)
    R.add(True, "embedded keywords == CSV keywords", not mis_k,
          "%d mismatch: %s" % (len(mis_k), mis_k[:4]))

    unkeyed = [f for f in jpgs if not (meta.get(f, {}).get("Keywords"))]
    R.add(True, "every file has embedded keywords", not unkeyed,
          "%d with none: %s" % (len(unkeyed), unkeyed[:4]))

    # ---------- 6. evidence exists, covers the batch, and is not stale ----------
    # qc.json records what each image WAS. Compare that to what it IS, on the pixels:
    # dimensions exactly, bytes to within a megabyte. A metadata write costs kilobytes and
    # is ignored; a resize or re-encode costs megabytes and is caught.
    METADATA_SLACK = 1_000_000
    qp = os.path.join(outdir, "qc.json")
    if not os.path.exists(qp):
        R.add(True, "qc.py run", False, "missing %s" % qp)
    else:
        d = json.load(open(qp, encoding="utf-8"))["files"]
        qrows = list(d.values()) if isinstance(d, dict) else d
        rec = {r["filename"]: r for r in qrows}
        gap = sorted(set(jpgs) - set(rec))
        changed = []
        for f in jpgs:
            r, m = rec.get(f), meta.get(f, {})
            if not r:
                continue
            if r.get("width") != m.get("ImageWidth") or r.get("height") != m.get("ImageHeight"):
                changed.append("%s (resized)" % f)
            elif abs((r.get("bytes") or 0) - (m.get("FileSize") or 0)) > METADATA_SLACK:
                changed.append("%s (re-encoded: qc saw %s, now %s)"
                               % (f, r.get("bytes"), m.get("FileSize")))
        R.add(True, "qc.py run and current", not gap and not changed,
              ("%d not covered %s; " % (len(gap), gap[:3]) if gap else "") +
              ("STALE for %d: %s" % (len(changed), changed[:3]) if changed else ""))

    op = os.path.join(outdir, "ocr.json")
    if not os.path.exists(op):
        R.add(True, "ocr_scan.py run", False, "missing %s" % op)
    else:
        try:
            covered = set(json.load(open(op, encoding="utf-8")).keys())
            gap = sorted(set(jpgs) - covered)
            R.add(True, "ocr_scan.py run", not gap,
                  "%d files not scanned: %s" % (len(gap), gap[:4]))
        except Exception as e:
            R.add(True, "ocr_scan.py run", False, "unreadable: %s" % e)

    notes = os.path.join(batch, "REVIEW_NOTES.md")
    R.add(True, "REVIEW_NOTES.md written", os.path.exists(notes), notes)

    # ---------- 7. advisory: judgment items should be recorded, not merely done ----------
    hi_iso = [f for f, x in meta.items() if (x.get("ISO") or 0) > 800]
    R.add(False, "high-ISO frames measured", not hi_iso,
          "%d above ISO 800; confirm with noise_immerkaer.py: %s" % (len(hi_iso), hi_iso[:4]))

    for key, label in [("REMOVED", "removals documented"),
                       ("NOT_DUPES", "cleared dupe candidates recorded"),
                       ("NOTES", "per-file notes recorded")]:
        R.add(False, label, bool(getattr(mod, key, None)), "items module has no %s" % key)

    # ---------- 8. qc verdicts, with known false positives suppressed ----------
    qp = os.path.join(outdir, "qc.json")
    if os.path.exists(qp):
        d = json.load(open(qp, encoding="utf-8"))["files"]
        qrows = list(d.values()) if isinstance(d, dict) else d
        real = []
        for r in qrows:
            if r["filename"] not in jpgs:
                continue
            fails = [c for c in (r.get("fails") or []) if c not in SUPPRESSED]
            if fails:
                real.append((r["filename"], fails))
        R.add(False, "qc.py failures (suppressed removed)", not real, "%s" % real[:5])

    # ---------- 9. metadata lint: title and keyword quality ----------
    try:
        import metadata_lint as ML
        lb, lw = ML.lint(items, ML.collect_names(mod, items))
        R.add(True, "metadata lint (titles/keywords)", not lb,
              "%d blocking: %s" % (len(lb), ["%s %s" % (c, f) for c, f, _ in lb[:3]]))
        R.add(False, "metadata lint advisories", not lw,
              "%d: %s" % (len(lw), sorted({c for c, _, _ in lw})[:5]))
        if lb and a.verbose:
            for c, f, d in lb:
                print("   LINT %-32s %-14s %s" % (c, f, d))
    except Exception as e:
        R.add(True, "metadata lint (titles/keywords)", False, "lint failed to run: %s" % e)

    print()
    R.show(verbose=a.verbose)
    blocks, warns = R.block_failures(), R.advisories()
    print()
    print("=" * 78)
    if blocks:
        print("NOT READY. %d blocking failure(s):" % len(blocks))
        for _, name, _, detail in blocks:
            print("   %-34s %s" % (name, detail))
    else:
        print("READY TO UPLOAD. All %d blocking checks pass." % sum(1 for r in R.rows if r[0]))
    if warns:
        print()
        print("%d advisory item(s) - the owner's call, not blocking:" % len(warns))
        for _, name, _, detail in warns:
            print("   %-34s %s" % (name, detail))
    print("=" * 78)
    raise SystemExit(1 if blocks else 0)


if __name__ == "__main__":
    main()
