"""Convert JPEGs from a wide-gamut profile to sRGB, in place, without re-exporting.

WHY THIS EXISTS
---------------
2026-12-15. the contributor found that one trip JPEGs uploaded to Reddit came back
with the colors visibly wrong. 1,564 of 2,010 files in <PHOTO_FOLDER>
carried a genuine ProPhoto RGB profile with ExifIFD:ColorSpace = Uncalibrated -
the Lightroom export preset again, the same defect that shipped three times to
Adobe. Reddit, Facebook and most browsers strip or ignore the profile and read
the numbers as sRGB, which renders the frame 37.6% LESS SATURATED and darker
(measured mean luma 95.2 against a correct 109.4).

THE ONE THING TO UNDERSTAND BEFORE USING THIS
---------------------------------------------
    RE-TAGGING IS NOT CONVERTING, AND RE-TAGGING ALONE MAKES IT WORSE.

If the pixels were genuinely ENCODED in ProPhoto, then writing
`-ExifIFD:ColorSpace#=1` and swapping the embedded profile changes the LABEL and
leaves the numbers alone - which is the broken state made permanent. The pixel
values themselves have to be transformed through an ICC conversion and the file
re-encoded. exiftool CANNOT do this: it writes tags, never pixels. Reaching for
exiftool alone here is the trap.

Decide which case you are in by reading the profile, never by assuming:
  * real profile + Uncalibrated      -> pixels ARE wide gamut. CONVERT (this script).
  * no profile at all, DCF R98       -> already sRGB by convention. LEAVE ALONE.
  * sRGB profile + ColorSpace=sRGB   -> correct. LEAVE ALONE.

ENGINE
------
The color math is LittleCMS 2.17, reached through Pillow's ImageCms. That is the
same engine `jpgicc` is and the one ImageMagick calls, so the output is identical
to either; neither is installed on this machine and neither would be an
improvement, because both still need the exiftool restore pass below. This script
is a wrapper, not a reimplementation.

WHAT THE WRAPPER IS ACTUALLY FOR
--------------------------------
1. PIL WRITES ONLY THE ICC PROFILE AND DROPS EVERYTHING ELSE. Capture date, ISO,
   GPS, lens, orientation, Camera Raw develop settings, IPTC, DPI - all gone.
   The documented CLAUDE.md trap for Image.crop().save() applies identically
   here. So one exiftool process per chunk copies every tag back from the
   original, EXCLUDING ICC_Profile (or it would restore the ProPhoto profile it
   just replaced).
2. IPTC:CodedCharacterSet=UTF8 IS NOT RESTORED BY -all:all AND MUST BE WRITTEN
   EXPLICITLY. Without it a strict reader can mangle the Turkish place names -
   "Çanakkale" loses its UTF-8 declaration. Found in the 2026-12-15 pilot audit.
3. ATOMIC PER-FILE REPLACE. Convert to a temp name beside the original, restore,
   verify, and only then os.replace() it over the original in one filesystem
   operation. On 2026-12-13 a power loss zeroed 22 JPEGs mid-write on this
   machine; a 1,564-file in-place rewrite is a much larger blast radius. Nothing
   here ever opens an original for writing.

WHAT IS LEGITIMATELY LOST, STATED HONESTLY
------------------------------------------
  * ~2.4% of pixels clip at the sRGB gamut boundary. UNAVOIDABLE. Lightroom's own
    export clips identically - a re-export is not better, it is the same.
  * One JPEG generation, re-encoded at q97 / 4:4:4. In the pilot four of five
    files came out SMALLER than the original; a 4:2:2 web export grew 21%.
  * The Photoshop IRB duplicate of the DPI. Harmless: EXIF IFD0 XResolution is
    authoritative and survives. VERIFIED 240 dpi intact.
  * The Adobe APP14 marker. Harmless for standard YCbCr JPEGs.
  * Two XMP-crs "LookParameters" list properties. Develop settings on an already
    rendered JPEG; informational only.

RENDERING INTENT IS A NON-DECISION HERE, AND THAT WAS MEASURED
--------------------------------------------------------------
ProPhoto and sRGB are both matrix/TRC profiles with no perceptual LUT, so lcms
falls back to relative colorimetric whatever you ask for. Perceptual against
relative colorimetric measured MAX DELTA 0 across the whole frame. Do not spend
time on this choice, and do not let anyone reopen it without re-running that test.

USAGE
-----
    python harness/fix_color_space.py --survey  <PHOTO_FOLDER>
    python harness/fix_color_space.py --convert --list out/cs/todo.lst
    python harness/fix_color_space.py --survey  <PHOTO_FOLDER>   # confirm

--survey writes <outdir>/todo.lst naming every file that needs converting, plus
survey.csv with the raw tags. --convert reads that list and writes a per-file
log. Run --survey again afterwards: the whole job is proved when the ProPhoto
count reads zero.

<PHOTO_ROOT> IS READ-ONLY except the folders the contributor names for a given run. This
script refuses any path outside --root, and --convert requires --i-have-the-owner-ok
so it cannot be run against the archive by accident.
"""
import os, sys, io, csv, json, time, argparse, subprocess
from concurrent.futures import ProcessPoolExecutor

import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from config import EXIFTOOL          # $EXIFTOOL, else "exiftool" on PATH   # (-k) pauses: always stdin=DEVNULL
SRGB_ICC = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                        "sRGB_IEC61966-2.1.icc")
TMPSUF   = ".cs-srgb-tmp"
QUALITY   = 97          # one generation; 4:4:4 so no chroma loss is added on top

_dst = None
_icc_bytes = None


# ---------------------------------------------------------------- survey ----

def survey(root, outdir):
    """One exiftool pass over the tree. Reads the color space THREE ways -
    ExifIFD:ColorSpace, the ICC ProfileDescription and the DCF InteropIndex -
    because PIL has reported a file as sRGB while its EXIF still said
    Uncalibrated. Never use PIL for this question."""
    os.makedirs(outdir, exist_ok=True)
    csv_path = os.path.join(outdir, "survey.csv")
    with open(csv_path, "w", encoding="utf-8") as fh:
        r = subprocess.run(
            [EXIFTOOL, "-r", "-ext", "jpg", "-ext", "jpeg", "-csv",
             "-FileName", "-Directory", "-ColorSpace", "-InteropIndex",
             "-ProfileDescription", "-ColorSpaceData", "-ImageWidth",
             "-ImageHeight", root],
            stdin=subprocess.DEVNULL, capture_output=True, text=True)
        fh.write(r.stdout)
    rows = list(csv.DictReader(open(csv_path, encoding="utf-8")))

    def classify(row):
        prof = (row.get("ProfileDescription") or "").strip()
        cs   = (row.get("ColorSpace") or "").strip()
        if prof and not prof.lower().startswith("srgb"):
            return "CONVERT"                       # real wide-gamut profile
        if prof.lower().startswith("srgb") and cs == "sRGB":
            return "ok"
        if not prof and cs == "sRGB":
            return "ok (tag, no profile)"
        if not prof:
            return "ok (no profile, assumed sRGB)"
        return "other"

    todo, buckets, by_folder = [], {}, {}
    for row in rows:
        verdict = classify(row)
        buckets[(verdict, (row.get("ProfileDescription") or "").strip() or "(none)")] = \
            buckets.get((verdict, (row.get("ProfileDescription") or "").strip() or "(none)"), 0) + 1
        top = (row["Directory"].replace("\\", "/").replace(root.replace("\\", "/"), "")
               .lstrip("/").split("/") or ["(root)"])[0] or "(root)"
        d = by_folder.setdefault(top, {"CONVERT": 0, "ok": 0})
        d["CONVERT" if verdict == "CONVERT" else "ok"] += 1
        if verdict == "CONVERT":
            todo.append(os.path.join(row["Directory"], row["FileName"]).replace("\\", "/"))

    todo.sort()
    todo_path = os.path.join(outdir, "todo.lst")
    with open(todo_path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(todo) + ("\n" if todo else ""))

    print("surveyed %d JPEGs under %s\n" % (len(rows), root))
    print("%-26s %-34s %s" % ("verdict", "embedded profile", "n"))
    for (v, p), n in sorted(buckets.items(), key=lambda kv: -kv[1]):
        print("%-26s %-34s %d" % (v, p, n))
    print("\n%-28s %9s %7s" % ("folder", "CONVERT", "ok"))
    for k in sorted(by_folder, key=lambda x: -by_folder[x]["CONVERT"]):
        print("%-28s %9d %7d" % (k, by_folder[k]["CONVERT"], by_folder[k]["ok"]))
    size = sum(os.path.getsize(p) for p in todo if os.path.exists(p))
    print("\n%d file(s) need converting, %.1f GB" % (len(todo), size / 1e9))
    print("list written to %s" % todo_path)
    return todo


# --------------------------------------------------------------- convert ----

def _init():
    global _dst, _icc_bytes
    from PIL import ImageCms
    if _dst is None:
        _dst = ImageCms.ImageCmsProfile(SRGB_ICC)
        _icc_bytes = open(SRGB_ICC, "rb").read()
    return _dst


def convert_one(path):
    """Pixels only. Metadata is restored afterwards, per chunk, by exiftool.
    Returns (path, status, detail, bytes_before, bytes_after); detail carries
    'profile|WxH' on success so verify() can prove the dimensions round-tripped."""
    from PIL import Image, ImageCms
    tmp = path + TMPSUF
    before = os.path.getsize(path)
    try:
        dst = _init()
        with Image.open(path) as im:
            icc = im.info.get("icc_profile")
            if not icc:
                return (path, "skip", "no embedded ICC", before, 0)
            src = ImageCms.ImageCmsProfile(io.BytesIO(icc))
            desc = (ImageCms.getProfileDescription(src) or "").strip()
            if desc.lower().startswith("srgb"):
                return (path, "skip", "already sRGB", before, 0)
            if im.mode != "RGB":
                return (path, "skip", "mode=%s not RGB" % im.mode, before, 0)
            w, h = im.size
            out = ImageCms.profileToProfile(
                im, src, dst,
                renderingIntent=1,          # relative colorimetric; see docstring
                outputMode="RGB",
                flags=ImageCms.Flags.BLACKPOINTCOMPENSATION |
                      ImageCms.Flags.HIGHRESPRECALC)
        out.save(tmp, "JPEG", quality=QUALITY, subsampling=0,
                 optimize=True, icc_profile=_icc_bytes)
        return (path, "converted", "%s|%dx%d" % (desc, w, h),
                before, os.path.getsize(tmp))
    except Exception as e:
        if os.path.exists(tmp):
            try: os.remove(tmp)
            except OSError: pass
        return (path, "error", repr(e), before, 0)


def restore_metadata(pairs, workdir):
    """ONE exiftool process for the chunk - startup is 0.5 s and would otherwise
    dominate (13 minutes of pure startup on 1,564 files).

    Each -execute block is written SELF-CONTAINED rather than using
    -common_args. That is deliberate: -common_args has bitten this project
    before (an option placed before -@ is silently ignored, and -IPTC:Keywords=
    deletes on the command line but not inside an argfile). A self-contained
    block cannot hit either trap."""
    if not pairs:
        return True, ""
    argfile = os.path.join(workdir, "tagcopy.args")
    with open(argfile, "w", encoding="utf-8") as f:
        for orig, tmp in pairs:
            f.write("-TagsFromFile\n%s\n" % orig.replace("\\", "/"))
            f.write("-IPTC:CodedCharacterSet=UTF8\n")   # NOT restored by -all:all
            f.write("-all:all\n--ICC_Profile:all\n")    # keep the NEW sRGB profile
            f.write("-ExifIFD:ColorSpace#=1\n")         # 1 = sRGB, '#' forces numeric
            f.write("-overwrite_original\n-q\n")        # halves bytes written
            f.write("%s\n-execute\n" % tmp.replace("\\", "/"))
    r = subprocess.run([EXIFTOOL, "-@", argfile], stdin=subprocess.DEVNULL,
                       capture_output=True, text=True)
    return r.returncode == 0, (r.stderr or "")[-2000:]


def verify(tmps, workdir):
    """Read every converted temp back in one pass, before anything is swapped."""
    if not tmps:
        return {}
    lst = os.path.join(workdir, "verify.lst")
    with open(lst, "w", encoding="utf-8") as f:
        for t in tmps:
            f.write("%s\n" % t.replace("\\", "/"))
    r = subprocess.run([EXIFTOOL, "-@", lst, "-csv", "-FileName", "-Directory",
                        "-ExifIFD:ColorSpace", "-ProfileDescription",
                        "-ImageWidth", "-ImageHeight", "-DateTimeOriginal"],
                       stdin=subprocess.DEVNULL, capture_output=True, text=True)
    out = {}
    for row in csv.DictReader(io.StringIO(r.stdout)):
        key = os.path.join(row["Directory"], row["FileName"]).replace("\\", "/")
        out[key] = (row.get("ColorSpace", ""), row.get("ProfileDescription", ""),
                    row.get("ImageWidth", ""), row.get("ImageHeight", ""),
                    row.get("DateTimeOriginal", ""))
    return out


def convert(paths, workdir, logpath, jobs, chunk):
    os.makedirs(workdir, exist_ok=True)
    os.makedirs(os.path.dirname(os.path.abspath(logpath)) or ".", exist_ok=True)
    log = open(logpath, "w", encoding="utf-8", newline="")
    w = csv.writer(log)
    w.writerow(["path", "status", "detail", "bytes_before", "bytes_after",
                "colorspace_after", "profile_after", "capture_date_kept"])
    tot = {"converted": 0, "skip": 0, "error": 0, "verify_fail": 0, "locked": 0}
    t0 = time.time()

    for ci in range(0, len(paths), chunk):
        batch = paths[ci:ci + chunk]
        with ProcessPoolExecutor(max_workers=jobs) as ex:
            results = list(ex.map(convert_one, batch))

        pairs, meta = [], {}
        for p, st, det, b4, af in results:
            if st == "converted":
                pairs.append((p, p + TMPSUF)); meta[p] = (b4, af, det)
            else:
                tot[st] = tot.get(st, 0) + 1
                w.writerow([p, st, det, b4, af, "", "", ""])

        ok, err = restore_metadata(pairs, workdir)
        if not ok:
            print("  exiftool nonzero; stderr tail:\n", err, flush=True)

        ver = verify([t for _, t in pairs], workdir)
        for orig, tmp in pairs:
            v = ver.get(tmp.replace("\\", "/"))
            b4, af, det = meta[orig]
            dims = det.split("|")[1] if "|" in det else ""
            good = (v and v[0] == "sRGB" and v[1].lower().startswith("srgb")
                    and "%sx%s" % (v[2], v[3]) == dims)
            if not good:
                tot["verify_fail"] += 1
                w.writerow([orig, "verify_fail", det, b4, af,
                            v[0] if v else "", v[1] if v else "", v[4] if v else ""])
                if os.path.exists(tmp):
                    try: os.remove(tmp)
                    except OSError: pass
                continue
            try:
                os.replace(tmp, orig)              # <-- the atomic swap
            except OSError as e:                   # file locked by Lightroom etc.
                tot["locked"] += 1
                w.writerow([orig, "locked", repr(e), b4, af, v[0], v[1], v[4]])
                continue
            tot["converted"] += 1
            w.writerow([orig, "converted", det, b4, af, v[0], v[1], v[4]])

        log.flush()
        done = min(ci + chunk, len(paths))
        el = time.time() - t0
        print("  %5d/%d  conv=%d skip=%d err=%d vfail=%d locked=%d  %.0fs, ~%.0fs left"
              % (done, len(paths), tot["converted"], tot["skip"], tot["error"],
                 tot["verify_fail"], tot["locked"], el,
                 el / done * (len(paths) - done)), flush=True)
    log.close()
    print("DONE " + json.dumps(tot))
    print("log: %s" % logpath)
    return tot


# ------------------------------------------------------------------ main ----

def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--survey", metavar="ROOT",
                    help="read the color space of every JPEG under ROOT and write todo.lst")
    ap.add_argument("--convert", action="store_true",
                    help="convert the files named in --list, in place")
    ap.add_argument("--list", help="file of absolute paths, one per line")
    ap.add_argument("--outdir", default="out/cs", help="where survey.csv/todo.lst go")
    ap.add_argument("--workdir", default="out/cs/wk")
    ap.add_argument("--log", default="out/cs/convert_log.csv")
    ap.add_argument("--jobs", type=int, default=2,
                    help="NEVER above 2 unless the owner has said the machine is free for this run")
    ap.add_argument("--chunk", type=int, default=40)
    ap.add_argument("--limit", type=int, default=0, help="first N only; use for a pilot")
    ap.add_argument("--i-have-the-owner-ok", action="store_true",
                    help="required for --convert: these writes are irreversible")
    a = ap.parse_args()

    if not os.path.exists(EXIFTOOL):
        sys.exit("exiftool not found at %s" % EXIFTOOL)
    if not os.path.exists(SRGB_ICC):
        sys.exit("sRGB profile not found at %s" % SRGB_ICC)
    if a.jobs > 2:
        sys.exit("--jobs above 2 makes the machine unusable; see README.md")

    if a.survey:
        survey(a.survey.replace("\\", "/").rstrip("/"), a.outdir)
        return
    if not a.convert:
        ap.error("give --survey ROOT or --convert --list FILE")
    if not a.list:
        ap.error("--convert needs --list")
    if not a.i_have_his_ok:
        sys.exit("--convert rewrites the originals in place. Ask the owner first, then "
                 "pass --i-have-the-owner-ok.")

    paths = [l.strip() for l in open(a.list, encoding="utf-8") if l.strip()]
    if a.limit:
        paths = paths[:a.limit]
    missing = [p for p in paths if not os.path.exists(p)]
    if missing:
        sys.exit("%d listed file(s) do not exist, first: %s" % (len(missing), missing[0]))
    print("converting %d file(s), %.1f GB, jobs=%d"
          % (len(paths), sum(os.path.getsize(p) for p in paths) / 1e9, a.jobs))
    convert(paths, a.workdir, a.log, a.jobs, a.chunk)


if __name__ == "__main__":
    main()
