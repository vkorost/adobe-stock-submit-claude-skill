---
name: fix-color-space
description: Diagnose and repair the color space of exported JPEGs - ProPhoto RGB, Adobe RGB or an untagged file that should be sRGB - by converting the pixels in place, without re-exporting from Lightroom. Use whenever colors look wrong, flat, dull or desaturated after uploading somewhere (a photo-sharing site, Facebook, Zenfolio, a print service), whenever a file reads ProPhoto RGB or ColorSpace=Uncalibrated, whenever a batch has to be proved sRGB before upload, or when asked whether a profile can be fixed on the file itself. Also when a Lightroom export preset is suspected of shipping the wrong profile again.
---

# Fixing the color space on exported JPEGs

## The one thing to understand first

> **RE-TAGGING IS NOT CONVERTING, AND RE-TAGGING ALONE MAKES IT WORSE.**

If the pixels were genuinely **encoded** in ProPhoto, writing
`-ExifIFD:ColorSpace#=1` and swapping the embedded profile changes the *label*
and leaves the *numbers* untouched. That is the broken state made permanent and
much harder to spot later. **exiftool cannot fix this** - it writes tags, never
pixels. Reaching for exiftool alone is the trap, and it is an attractive one
because this project already uses exiftool for everything else.

The pixels have to go through an ICC transform and the file has to be
re-encoded. That is what `harness/fix_color_space.py` does.

## The commands

```bash
python harness/fix_color_space.py --survey  <PHOTO_FOLDER>
python harness/fix_color_space.py --convert --list out/cs/todo.lst --i-have-the-owner-ok
python harness/fix_color_space.py --survey  <PHOTO_FOLDER>   # prove it
```

**The job is finished when the second survey reads zero CONVERT.** Not when the
converter says DONE - run the survey again and read the number.

`--convert` refuses to run without `--i-have-the-owner-ok`, because it rewrites their
originals irreversibly. **That flag means they was asked and said yes, for this
run.** It is not a formality to be passed by reflex.

## Diagnose before you touch anything: read it THREE ways

Never ask PIL. PIL has reported a converted file as sRGB while its EXIF still
said `Uncalibrated` and its XMP still said ProPhoto RGB. Read
`ExifIFD:ColorSpace`, the ICC `ProfileDescription` and the DCF `InteropIndex`
with exiftool, in one pass. `--survey` does exactly this.

| what you read | what it means | what to do |
|---|---|---|
| real profile (`ProPhoto RGB`, `Adobe RGB`) + `ColorSpace: Uncalibrated` | the pixels **are** wide gamut | **CONVERT** |
| `sRGB IEC61966-2.1` + `ColorSpace: sRGB` | correct | leave alone |
| no profile at all + `InteropIndex: R98` | camera original, sRGB by DCF convention | **leave alone** |
| no profile, no `ColorSpace` tag | browsers assume sRGB; usually fine | leave alone unless Adobe is the destination |

**Confirm a profile is genuine from its primaries, not its name.** Real ProPhoto
reads white point `0.9642 1 0.82489` and red primary `0.79767 0.28804 0`
(Kodak ROMM, D50). A name alone can be wrong; the matrix cannot.

## What the damage actually is, measured

a photo-sharing site, Facebook and most browsers strip or ignore the embedded profile and read
the numbers as sRGB. Measured on their one trip files, 2026-12-15:

| | ProPhoto numbers read as sRGB | correctly converted |
|---|---|---|
| mean saturation | 0.2627 | **0.3620** |
| mean luma | 95.2 | **109.4** |

**The frame comes out 37.6% less saturated and visibly darker.** That is the
"colors are off" complaint, and it is entirely explained by this.

## Rendering intent is a NON-DECISION here, and that was measured

ProPhoto and sRGB are both matrix/TRC profiles with **no perceptual LUT**, so
lcms falls back to relative colorimetric whichever intent is requested.
Perceptual against relative colorimetric measured **max delta 0** across a whole
frame. Do not spend time on it. Do not let it be reopened without re-running
that comparison.

## What is lost, stated honestly, because some of it is real

- **~2.4% of pixels clip at the sRGB gamut boundary. UNAVOIDABLE.** Lightroom's
  own export clips identically. **A re-export from Lightroom is not better than
  this - it is the same.** Say that plainly rather than implying the script is a
  compromise.
- **One JPEG generation**, re-encoded at q97 / 4:4:4. Four of five pilot files
  came out *smaller* than the original; a 4:2:2 web export grew 21%. **Check the
  new size against any destination ceiling** - Adobe's is 45,000,000 bytes.
- **The Photoshop IRB duplicate of the DPI.** Harmless - EXIF `IFD0:XResolution`
  is authoritative and survives. Verified 240 dpi intact.
- **The Adobe APP14 marker.** Harmless for standard YCbCr JPEGs.
- **Two XMP-crs "LookParameters" list properties.** Develop settings on an
  already rendered JPEG; informational only.

Everything else survives and was audited tag by tag: capture date, ISO, lens,
GPS, orientation, the Camera Raw develop settings, IPTC, the stock title, and
the Turkish place names.

## The traps this script exists to avoid

| trap | what happens | the fix, already in the script |
|---|---|---|
| **PIL writes ONLY the ICC profile** | capture date, ISO, GPS, lens, orientation, develop settings, IPTC and DPI are all silently gone | one exiftool process per chunk copies every tag back from the original, excluding `ICC_Profile` so the new sRGB profile survives |
| **`IPTC:CodedCharacterSet=UTF8` is NOT restored by `-all:all`** | a strict reader mangles the accents - `Çanakkale` loses its UTF-8 declaration | written explicitly, before the tag copy |
| **`--ICC_Profile:all` omitted** | exiftool cheerfully restores the ProPhoto profile over the sRGB one just written, and the file looks fixed while being broken | the exclusion is mandatory, never optional |
| **one exiftool per file** | 0.5 s startup each - 13 minutes of pure startup on 1,564 files | one process per chunk via `-@` argfile |
| **`-common_args` with `-execute`** | an option before `-@` is silently ignored; `-IPTC:Keywords=` deletes on the command line but not in an argfile | every `-execute` block is written **self-contained**, so neither trap can be hit |
| **overwriting in place** | a power loss mid-write zeroed 22 JPEGs on this machine on 2026-12-13 | convert to a temp beside the original, restore, verify, then one `os.replace()`. **No original is ever opened for writing.** |

## Verify by decoding, not by reading the tag

A tag saying sRGB proves the label. It does not prove the pixels moved. The
script's own gate checks color space, profile description **and exact pixel
dimensions** before each swap, and refuses the file otherwise.

For a pilot, go further and compare the converted file's decoded pixels against
an independent conversion of the original. Agreement to **mean 0.8-1.2 levels
out of 255** is the expected result - that residue is q97 JPEG quantization, not
conversion error. A larger delta means something is wrong.

**Always pilot on copies first**, one file from each folder, and diff every tag
between original and converted. That audit is what found the
`CodedCharacterSet` loss, which nothing else would have caught until a Turkish
title came out as mojibake months later.

## Tooling: do not reimplement the color math, and do not install anything first

The arithmetic is **LittleCMS 2.17**, reached through Pillow's `ImageCms`. That
is the same engine `jpgicc` *is* and the one ImageMagick calls by default, so the
output is byte-identical to either.

| tool | verdict |
|---|---|
| **Pillow + lcms** | installed, validated here. Use it. |
| `jpgicc` (LittleCMS's own) | the canonical one-liner, but not installed and no clean Windows package |
| ImageMagick | `magick in.jpg -profile sRGB.icc out.jpg`; same engine, so identical colors, **but still needs the exiftool restore pass** and drops some of the same blocks. Not an improvement. |
| exiftool alone | **cannot do this at all.** See the top of this file. |

So the answer to "isn't there a command line tool for this" is: yes, and it uses
the same library, and swapping to it would change nothing about the pixels. Say
that rather than implying hand-rolled math.

## Scope and safety

- **`<PHOTO_ROOT>` is read-only except the folders they names for a given run.** Survey
  freely; convert only what they has pointed at.
- **Camera originals are not a defect.** A file with no profile and DCF `R98` is
  already sRGB by convention. Converting it would be a pointless re-encode of an
  untouched original. Leave `originals/` alone.
- **Never pass `--jobs` above 2.** The script refuses; the rule is from the
  2026-11-13 freeze.
- **Re-run the survey at the end and quote the number.** "DONE" from the
  converter is the script's opinion; the survey is the evidence.

## Where this came from

2026-12-15. He reported that one trip frames uploaded to a photo-sharing site had the
colors off and asked whether the profile could be fixed on the files without
re-exporting from Lightroom. The survey found **1,564 of 2,010 JPEGs in
ProPhoto RGB** - `BOOK/` 884, `REDDIT/` 356, `jpg/` 134, `FB/` 123,
`Zenfolio/` 65, `export/` 2 - against `STOCK/` at **0 of 310**, because those
batches had already been checked for Adobe.

**The export preset is the root cause and it is a repeat offender.** It shipped
ProPhoto to Adobe three times before this. See the ProPhoto section in
`README.md`. **Read the color space before anything else, every time, on every
new export** - it is the only condition this project has ever found that
*guarantees* a refusal, and it is invisible on screen.
