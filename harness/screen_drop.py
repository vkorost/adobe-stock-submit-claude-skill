"""The mechanical half of the drop triage. Run it on every new drop.

Written 2026-12-27 to screen each new drop of candidates as it arrives
and you will triage it." Three buckets - SHIP, FIX, DEAD - recorded in
`TRIAGE.md` at the project root.

WHAT THIS SCRIPT DOES AND, MUCH MORE IMPORTANTLY, WHAT IT DOES NOT
-------------------------------------------------------------------
It does the part that is deterministic and therefore must never be re-improvised:
color space three ways, the two hard gates, the scene cap, the filename-collision
check, OCR, and previews. Every one of those is a thing that was done by hand on
2026-12-27 with ad-hoc scripts, TWO OF WHICH WERE WRONG, and the wrongness was only
caught because the numbers were impossible (a wordmark measured LARGER in the frame
shot from further away). A deterministic step belongs in a file, not in a session.

**IT CANNOT PUT A FILE IN THE SHIP BUCKET.** The rights read - a brand on a building,
a mural on a wall, an advertisement on a barge, a car grille in the foreground, a
house in the near ground, a face - is done BY EYE on previews and 1:1 crops. This
script only ever moves a file DOWNWARD: it can mark one DEAD or FIX, never SHIP.

**OCR CONFIRMS, IT NEVER CLEARS.** Measured on one real batch: tesseract found
2 of roughly 12 real wordmarks, about 17 per cent. It returned ZERO words on
a frame.jpg, a frame carrying FIVE legible corporate brands. A clean OCR result is
not evidence of anything. The same thing happened elsewhere, where a sponsor wordmark
at 15 px was found by eye and tesseract could not read it at all.

THE BAND, which comes from measured verdicts and not from taste
---------------------------------------------------------------
    >  58 px cap height   DROP   - a frame ELICELIK was dropped at 58, OCR saw 62
    15-58 px              FLAG   - a frame Turkcell 57, a frame signs 56, both held
    <  15 px              ship   - a frame ICDAS shipped at 15, with the number recorded
    generic wording       ship   - a frame GIRILMEZ shipped at 45: a prohibition
                                   notice naming no company is not a brand

Usage:
    python harness/screen_drop.py                      # every batch under DROPS
    python harness/screen_drop.py --batch batch-02     # one batch
    python harness/screen_drop.py --no-ocr             # skip the slow pass

Writes a JSON snapshot per run to out/screen/ and reports which files are NEW since
the previous snapshot, so a growing folder never gets re-screened from scratch and,
more to the point, a newly added file can never be silently skipped.
"""

import argparse
import datetime
import glob
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# Root holding the staged drop folders, one subfolder per drop: <root>/batch-01, etc.
# Override with --src, or set STOCK_DROPS in the environment.
SRC_ROOT = os.environ.get("STOCK_DROPS", "")
OUT_DIR = os.path.join(ROOT, "out", "screen")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from config import EXIFTOOL          # $EXIFTOOL, else "exiftool" on PATH

MAX_BYTES = 45_000_000
MIN_MP, MAX_MP = 4.0, 100.0
SCENE_GAP_S = 330
CAP_PER_SCENE = 3
DROP_PX, FLAG_PX = 58, 15

TAGS = [
    "-FileName", "-FileSize#", "-ImageWidth", "-ImageHeight",
    "-ExifIFD:ColorSpace", "-ICC_Profile:ProfileDescription", "-XMP-photoshop:ICCProfile",
    "-ISO", "-FocalLength", "-FNumber", "-Model",
    "-DateTimeOriginal", "-GPSLatitude", "-GPSLongitude",
    "-IPTC:ObjectName", "-XMP-dc:Title", "-IPTC:Keywords", "-XMP-dc:Subject",
]


def read_metadata(paths):
    """One exiftool process. Startup dominates: 0.5 s per invocation against 0.085 s
    per file when a single process is handed the whole list."""
    cmd = [EXIFTOOL, "-json", "-n"] + TAGS + list(paths)
    with open(os.devnull, "rb") as devnull:          # the (-k) binary waits for a keypress
        p = subprocess.run(cmd, stdin=devnull, capture_output=True)
    out = p.stdout.decode("utf-8", "replace")
    i = out.find("[")
    if i < 0:
        raise RuntimeError("exiftool returned no JSON:\n" + out[:2000])
    return json.loads(out[i:])


def check_colour(x):
    """The ONLY condition ever observed that GUARANTEES an Adobe refusal, and nothing
    about the picture shows it. Three ways, with exiftool, never with PIL - PIL has
    reported a converted file as sRGB while its EXIF still said Uncalibrated."""
    cs = x.get("ColorSpace")
    icc = str(x.get("ProfileDescription") or "")
    if cs is None:
        return "DEAD", "no ExifIFD:ColorSpace tag at all - guaranteed refusal"
    if cs == 65535:
        return "DEAD", "ColorSpace=Uncalibrated (65535)"
    if cs != 1:
        return "DEAD", "ColorSpace=%s, not sRGB" % cs
    if "sRGB" not in icc:
        return "DEAD", "ICC profile is %r, not sRGB" % (icc or "absent")
    return None, None


def check_gates(x):
    w, h = x.get("ImageWidth", 0), x.get("ImageHeight", 0)
    mp, b = w * h / 1e6, x.get("FileSize", 0)
    if b >= MAX_BYTES:
        return "FIX", "%.1f MB over the 45,000,000 ceiling - fit_limits.py" % (b / 1e6)
    if mp < MIN_MP:
        return "DEAD", "%.1f MP under Adobe's 4 MP floor" % mp
    if mp > MAX_MP:
        return "FIX", "%.1f MP over the 100 MP ceiling - fit_limits.py" % mp
    return None, None


def scenes(rows):
    """Group by capture-time gap. The cap binds on the SUBJECT, so this nominates a
    scene and never decides one - a photographer shoots a place from several positions and that is
    not a repeat. But the automatic check took 23 of 42 refusals on the last trip and
    15 of those sat in a scene shipped over the cap, so an over-cap group is always
    reported."""
    dated = []
    for r in rows:
        dt = r.get("DateTimeOriginal")
        if not dt:
            continue
        try:
            dated.append((datetime.datetime.strptime(dt, "%Y:%m:%d %H:%M:%S"), r["FileName"]))
        except ValueError:
            continue
    dated.sort()
    groups, cur, prev = [], [], None
    for t, f in dated:
        if prev and (t - prev).total_seconds() > SCENE_GAP_S:
            groups.append(cur)
            cur = []
        cur.append((t, f))
        prev = t
    if cur:
        groups.append(cur)
    return groups


def collisions(names):
    """Canon's counter wraps at 9999 and trips collide. outcomes.py is keyed by
    FILENAME, so a new file numbered like a one trip file would silently overwrite its
    verdict. Zero exact hits on 2026-12-27, but one new file sat two numbers from an already-decided
    Tepe's accepted a frame."""
    sys.path.insert(0, os.path.join(ROOT, "harness"))
    try:
        import outcomes as o
    except Exception as e:
        return None, "could not import outcomes.py: %s" % e
    known = set(o.REJECTED) | set(getattr(o, "ACCEPTED_BATCH01", []))
    for n in dir(o):
        if not n.isupper():
            continue
        v = getattr(o, n)
        if isinstance(v, list):
            known |= set(v)
        elif isinstance(v, dict):
            for vv in v.values():
                if isinstance(vv, list):
                    known |= set(vv)
    return sorted(set(names) & known), None


def ocr(paths):
    sys.path.insert(0, os.path.join(ROOT, "harness"))
    try:
        import ocr_scan
    except Exception as e:
        return {}, "ocr unavailable: %s" % e
    res = {}
    for p in paths:
        try:
            res[os.path.basename(p)] = ocr_scan.scan(p)
        except Exception as e:
            res[os.path.basename(p)] = [{"error": str(e)}]
    return res, None


def previews(paths, out_dir):
    from PIL import Image, ImageDraw
    Image.MAX_IMAGE_PIXELS = None
    os.makedirs(out_dir, exist_ok=True)
    made = []
    for p in paths:
        im = Image.open(p)
        w, h = im.size
        s = 1500.0 / max(w, h)
        q = im.resize((int(w * s), int(h * s)), Image.LANCZOS).convert("RGB")
        d = ImageDraw.Draw(q)
        lbl = os.path.basename(p)
        d.rectangle([0, 0, len(lbl) * 10 + 16, 28], fill=(0, 0, 0))
        d.text((8, 9), lbl, fill=(255, 255, 0))
        o = os.path.join(out_dir, lbl.rsplit(".", 1)[0] + "_p.jpg")
        q.save(o, quality=92)
        made.append(o)
    return made


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--batch", default=None, help="e.g. batch-02; default is all")
    ap.add_argument("--src", default=SRC_ROOT,
                    help="root to scan. Exists so the blocking checks can be TESTED "
                         "against deliberately broken files - see the module docstring.")
    ap.add_argument("--out", default=OUT_DIR, help="where snapshots go")
    ap.add_argument("--no-ocr", action="store_true")
    ap.add_argument("--no-previews", action="store_true")
    ap.add_argument("--preview-dir", default=None)
    a = ap.parse_args()

    # .jpg AND .jpeg AND uppercase. batch-02 arrived carrying two .jpeg files and a
    # *.jpg glob skipped both SILENTLY, which is the one failure this script exists to
    # prevent. Widened 2026-12-27, the hour it was written.
    base = os.path.join(a.src, a.batch or "*")
    paths, seen_lower = [], set()
    for ext in ("jpg", "jpeg", "JPG", "JPEG"):
        for p in glob.glob(os.path.join(base, "*." + ext)):
            if p.lower() not in seen_lower:
                seen_lower.add(p.lower())
                paths.append(p)
    paths.sort()
    if not paths:
        print("no jpg/jpeg under", base)
        return 0

    # Files whose NAME says a generative upscaler touched them. Adobe requires generative
    # AI content to be declared, and the project's standing "never mark content as
    # AI-generated" rests on the premise that none of it is. These break that premise.
    ai = [os.path.basename(p) for p in paths
          if any(k in os.path.basename(p).lower()
                 for k in ("gigapixel", "redefine", "topaz", "upscale", "-ai", "_ai"))]
    if ai:
        print("\n*** GENERATIVE-UPSCALER FILENAMES - the owner's call, NEVER decide this here ***")
        for n in ai:
            print("    " + n)
        print("    Adobe requires generative AI content to be declared. Do not declare it,")
        print("    and do not submit it undeclared, without asking the owner first.\n")

    out_dir = a.out
    os.makedirs(out_dir, exist_ok=True)
    prior = sorted(glob.glob(os.path.join(out_dir, "screen_*.json")))
    seen = set()
    if prior:
        with open(prior[-1], encoding="utf-8") as fh:
            seen = set(json.load(fh).get("files", {}))

    rows = read_metadata(paths)
    by_name = {r["FileName"]: r for r in rows}
    new = [n for n in by_name if n not in seen]

    print("=" * 78)
    print("DROP TRIAGE - mechanical pass. %d files, %d NEW since %s"
          % (len(rows), len(new), os.path.basename(prior[-1]) if prior else "(first run)"))
    print("=" * 78)
    if new:
        print("\nNEW THIS ROUND, these are the ones needing the by-eye rights read:")
        for n in sorted(new):
            print("    " + n)

    verdicts = {}
    print("\n--- COLOR SPACE + HARD GATES (blocking, mechanical) ---")
    bad = False
    for n in sorted(by_name):
        x = by_name[n]
        v, why = check_colour(x)
        if not v:
            v, why = check_gates(x)
        if v:
            bad = True
            verdicts[n] = {"bucket": v, "reason": why}
            print("    %-24s %-5s %s" % (n, v, why))
    if not bad:
        print("    all %d pass: correct sRGB three ways, inside 4-100 MP and under 45 MB" % len(rows))

    print("\n--- FILENAME COLLISIONS against outcomes.py ---")
    hits, err = collisions(list(by_name))
    if err:
        print("    " + err)
    elif hits:
        print("    *** COLLISION, outcomes.py is keyed by filename: %s" % ", ".join(hits))
    else:
        print("    none. (Camera counters wrap, so numbering can interleave across trips - keep checking.)")

    print("\n--- SCENE CAP (nominates, never decides) ---")
    # A file with no DateTimeOriginal CANNOT be scene-grouped, and the first version of
    # this script dropped such files from the report without a word - 24 files went in
    # and 23 came out. Found 2026-12-27 on a frame.jpg, whose EXIF had been stripped to
    # 87 tags from a normal 337. Name them, always: an ungrouped file is an UNCHECKED
    # file, not a safe one.
    undated = sorted(n for n, x in by_name.items() if not x.get("DateTimeOriginal"))
    if undated:
        print("    *** NO CAPTURE DATE, so NOT scene-checked - inspect these by eye: %s"
              % ", ".join(undated))
    over = []
    for i, g in enumerate(scenes(rows), 1):
        span = int((g[-1][0] - g[0][0]).total_seconds())
        tag = "OVER CAP" if len(g) > CAP_PER_SCENE else "ok"
        if len(g) > CAP_PER_SCENE:
            over.append([f for _, f in g])
        print("    scene %d: %2d frames, %s +%ds  %s"
              % (i, len(g), g[0][0].strftime("%Y-%m-%d %H:%M"), span, tag))
        if len(g) > CAP_PER_SCENE:
            for t, f in g:
                print("          %s  %s" % (t.strftime("%H:%M:%S"), f))

    print("\n--- EXIF COMPLETENESS ---")
    # Not an Adobe gate on its own - ColorSpace is what gets you refused, and that is
    # checked above. But a stripped file cannot be scene-grouped, cannot be cross-checked
    # for place, and tells you nothing about how it was processed.
    thin = sorted(n for n, x in by_name.items()
                  if not x.get("ISO") or not x.get("Model") or not x.get("FocalLength"))
    if thin:
        print("    *** EXIF STRIPPED (no ISO / Model / FocalLength): %s" % ", ".join(thin))
    else:
        print("    all %d carry camera, ISO and focal length" % len(rows))

    print("\n--- METADATA SEEDS ---")
    unseeded = [n for n, x in by_name.items()
                if not (x.get("ObjectName") or x.get("Title") or x.get("Keywords") or x.get("Subject"))]
    print("    %d of %d carry no title and no keywords" % (len(unseeded), len(rows)))
    nogps = [n for n, x in by_name.items() if not x.get("GPSLatitude")]
    print("    %d of %d carry no GPS - place names cannot be cross-checked" % (len(nogps), len(rows)))

    ocr_res = {}
    if not a.no_ocr:
        print("\n--- OCR (confirms, NEVER clears - ~17%% hit rate measured on batch-01) ---")
        ocr_res, err = ocr(paths)
        if err:
            print("    " + err)
        for n in sorted(ocr_res):
            big = [w for w in ocr_res[n] if isinstance(w, dict) and w.get("height_px", 0) >= FLAG_PX]
            drops = [w for w in big if w["height_px"] > DROP_PX and w.get("conf", 0) >= 70]
            if drops:
                for w in drops[:6]:
                    print("    %-24s %4dpx conf %.0f  %r  <== above the 58px drop line"
                          % (n, w["height_px"], w["conf"], w["text"]))
            elif big:
                print("    %-24s %d words in the 15-58px flag band" % (n, len(big)))
            else:
                print("    %-24s nothing - WHICH MEANS NOTHING, read it by eye" % n)

    prev_dir = a.preview_dir or os.path.join(out_dir, "previews")
    if not a.no_previews:
        made = previews(paths, prev_dir)
        print("\n--- PREVIEWS ---\n    %d written to %s" % (len(made), prev_dir))

    stamp = datetime.date.today().isoformat()
    snap = os.path.join(out_dir, "screen_%s.json" % stamp)
    with open(snap, "w", encoding="utf-8") as fh:
        json.dump({
            "run": datetime.datetime.now().isoformat(timespec="seconds"),
            "files": {n: {
                "bytes": by_name[n].get("FileSize"),
                "mp": round(by_name[n].get("ImageWidth", 0) * by_name[n].get("ImageHeight", 0) / 1e6, 1),
                "iso": by_name[n].get("ISO"),
                "focal": by_name[n].get("FocalLength"),
                "shot": by_name[n].get("DateTimeOriginal"),
                "mechanical": verdicts.get(n, {}),
            } for n in by_name},
            "new_this_round": sorted(new),
            "over_cap_scenes": over,
            "collisions": hits or [],
        }, fh, indent=1)
    print("\nsnapshot -> %s" % snap)

    print("\n" + "=" * 78)
    print("NOT DONE BY THIS SCRIPT, and it is the part that decides the bucket:")
    print("  - the rights read by eye on every preview, then 1:1 crops on anything")
    print("    that might be a brand, a mural, an advertisement, a vehicle, a private")
    print("    house or a face. A file reaches SHIP only that way.")
    print("  - record the verdict and the MEASUREMENT in TRIAGE.md.")
    print("=" * 78)
    return 0


if __name__ == "__main__":
    sys.exit(main())
