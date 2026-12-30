# Adobe's published acceptance rules, and what the outcomes say

Everything in the first half is Adobe's own published text, with the source URL. The
second half is what moderators actually did to one archive of 633 submitted files.
**Where they disagree, the outcomes win**, because the rules are a floor.

## Hard technical gates

Published numbers. Not tunable. A file that misses one is refused regardless of how good
it looks.

| Gate | Value |
|---|---|
| Format | JPEG for photographs |
| Color space | **sRGB, with the profile embedded** |
| Resolution | **4 MP minimum, 100 MP maximum** |
| File size | **45 MB maximum** |
| Filename | 30 characters maximum, including the extension |
| Watermarks, borders, timestamps, signatures, logos | none, anywhere in the frame |

Source: `submit-your-content/submit-photos/Adobe Stock photo submission requirements` →
https://helpx.adobe.com/stock/contributor/submit-your-content/submit-photos/technical-legal-requirements-photo-submission.html

Note what is **not** on that list: no minimum long edge in pixels, no DPI requirement, no
bit-depth requirement for JPEG. **The megapixel floor is the only dimensional constraint**,
which is what makes downsizing a legitimate repair.

### Color space is the only guaranteed killer, so check it first

**A missing or wrong color profile is the one condition ever observed that *guarantees*
refusal**, and nothing about the picture shows it. On one account a Lightroom export preset
shipped **ProPhoto RGB** three separate times, once on all 39 files of a batch — each one a
certain refusal as exported.

**Verify three ways with exiftool, never with PIL.** PIL will happily report a converted
file as sRGB while `ExifIFD:ColorSpace` still says Uncalibrated and
`XMP-photoshop:ICCProfileName` still says ProPhoto RGB. Read the **ICC profile
description**, the **EXIF tag** and the **XMP tag**, and require all three to agree.

**Re-tagging is not converting.** exiftool writes tags, never pixels: tagging a ProPhoto
file as sRGB makes it worse, not better. See the `fix-color-space` skill.

**And an sRGB re-export makes files BIGGER** — about 8% in one measured case, taking the
largest file from 40.8 MB to 44.0 MB, under 1 MB of headroom. A re-export at higher quality
crosses the ceiling and is refused mechanically.

## The refusal families

Adobe's moderators work from a taxonomy, and knowing which family a problem belongs to
tells you who can fix it and how. For the internal cause codes behind each, see
`moderation-mechanics.md`.

Sources: `content-moderation/Content refusal reasons in Adobe Stock` →
https://helpx.adobe.com/stock/contributor/content-moderation/common-reasons-content-refusal.html
and `content-moderation/Adobe Stock quality and technical standards` →
https://helpx.adobe.com/stock/contributor/content-moderation/quality-technical-standards-reasons-content-refusal.html

### 1. Non-compliance

Branding, logos, trademarks, **the names of government agencies**, and irrelevant or
misleading keywords. Mostly machine-detectable: OCR for the text, a read of your own
metadata for the keywords.

**Irrelevant metadata is a refusal reason in its own right**, which is why an invented
place name in a title is not a harmless guess.

### 2. Non-compliant image (cause 10)

A separate family with a page that lists three possible reasons and names none: another
artist's name, **undeclared generative AI content**, or general non-compliance. **Two files
in 633** have drawn it. Record it as unresolved; **if a third appears, look hard.**

**A generative upscaler is the live version of this risk.** Some upscalers offer a
*generative* mode that invents detail rather than interpolating it, and they leave the mode
in the output filename. **Adobe requires generative content to be declared, and undeclared
generative content is one of the three reasons behind this cause.** Read the filenames; a
filename can carry a compliance fact.

### 3. Intellectual property

Logos and trademarks, copyrighted artwork, sculpture and street art, modern architecture as
the primary subject without a release, and the places on Adobe's Known Restrictions list.
See `rights-and-restrictions.md`.

### 4. Similar content

**At most three variations of one photographed scenario.** The unit is the **scenario** —
not the file, not the day, not the location. Five frames of one tower from one standing
position are one scenario. The same tower from across the valley in different light is
arguably another, and Adobe's moderators make that call.

Source: `submit-your-content/submit-distinct-content/Photo submission best practices` →
https://helpx.adobe.com/stock/contributor/submit-your-content/submit-distinct-content/distinct-photo-submission-best-practices.html

**Part of it is automated and fires with no human attached**, labeled "Similar auto
rejected" in the portal's own data rather than with moderator-written text. On one trip it
was **the single largest cause: 23 of 42 refusals**, and **15 of the 23 sat in a scene
shipped over the three-frame cap.**

**Two corollaries that are easy to miss:**

- **Identical metadata across similar images is itself a trigger.** Three survivors of one
  scene need three genuinely different titles describing what differs. A shared title with
  a numeric suffix invites the refusal it was trying to dodge.
- **The comparison is against the collection, not against pending siblings.** Measured: 10
  of 12 kills sat within 12 frame numbers of an **accepted** frame, median gap 2. So
  spreading a scene across submissions does not protect it. **Only shipping fewer frames
  per scene does.**

**Opposite orientation does NOT protect a frame.** A portrait frame was refused as similar
content with accepted frames two and three numbers away. Shooting both orientations is
still right — buyers filter on orientation — but **expect the machine to take one of
them.**

### 5. Quality

Over- and underexposure, soft focus, poor white balance, over-sharpening, dust and sensor
spots, over- and undersaturation.

**Moderators inspect at 100 to 200 percent**, which is the single most important fact about
this family: a file that looks clean on a 1600 px preview can fail on a detail nobody would
notice at normal viewing size.

**But cause 9 is a bucket, not a measurement**, and subject-quality judgments are filed
under it too. See below, and `evidence-standards.md`.

## What the outcomes say

### Subject beats pixels, and it is not close

Four submissions from one trip, same camera, same tooling, same thresholds, kept
**21%, 82%, 33% and 76%.** No threshold explains that. Two of them went up in the **same
upload and were moderated in the same pass**, 43 points apart.

Per-site refusal rates across 225 files of one trip:

| kept | character of the site |
|---|---|
| **0–10%** | a dense city; hazy valley views; a roofed excavation (an IP effect, see below) |
| **25–30%** | managed tourist sites |
| **40–70%** | mixed |
| **89–100%** | open, dry, uncluttered ancient stone in good light |

**Five sites supplied 67 files at 92%; one city supplied 18 at 6%.** Site predicts a
quality refusal at **AUC 0.76** leave-one-out, better than any pixel metric (best 0.69).

**Read only the extremes.** Only 6 of 29 sites differ from the global rate at p < 0.05, and
after correcting for 29 comparisons just two survive. **The middle of that table is noise
and its ordering means nothing.**

### Within a site, the verdict is a coin

Measured directly at **randomness = 1.00**: of 316 within-scene pairs, 91 disagree (29%),
and shuffling the verdicts within each site gives exactly 91. It holds from 0.90 to 1.22
across every cut. **Only 16–19% of the uncertainty is explainable by anything measurable.**

**So predict a batch, never a file.** A 58-file batch at the global rate is 18 refusals
give or take 4. **Never explain an individual refusal, and never re-edit or resubmit one** —
forty times in one trip the identical twin of a refused frame was accepted.

Full working, and the two innocent explanations that were tested and failed, in
`evidence-standards.md`.

### And then there is the reviewer

**Strip the automatic kills out and eight of nine submissions pool to 97.4%, one rate
fitting all eight — while the ninth ran 22%, decided almost entirely by one person.** Read
`reviewer-variance.md` before quoting any rate at all.

### ISO: the rule that was right, then retired

**Round 1:** nothing above ISO 800 was accepted, 0 of 3, including two frames at ISO 12800.
**Round 2:** re-shooting that same site from the same archive at ISO 100 and 250 got **all
four frames accepted**, and everything from ISO 400 to 640 was accepted, 13 of 13.

**But ISO was only ever a stand-in for a broken grain estimator, and once grain could be
measured the ISO rule was plainly costing clean files.** Of 48 frames at ISO 800 or above in
one batch, **every one measured quieter than the noisiest sub-800 frame in the same batch**
(2.90 against 3.41), medians 1.28 and 0.75 against a 3.00 fail mark, and 22 sub-800 frames
were noisier than the median 800+ frame.

**Measure the frame with `noise_immerkaer.py`. Do not infer from the ISO number.** The
highest ISO ever shipped on this account was **5000**, measuring luma 0.36 — about an
eighth of the fail mark, and cleaner than an ISO 2000 frame beside it.

**Keep the substitution tactic**, though: a lower-ISO frame of the same subject from the
same archive is still a better file, and that swap is 4 for 4.

### The quality signal that is real, weak, and not a gate

Pooled over 58 quality refusals against 128 acceptances:

| metric | AUC | refused | accepted | reading |
|---|---|---|---|---|
| edge count | 0.69 | 533 | 346 | busier frames |
| sharpness (`acuity_p10`) | 0.65 | 1.19 | 1.11 | softer |
| ISO | 0.64 | 320 | 200 | |
| focal length | 0.63 | 100 mm | 50 mm | longer lens |
| sharpening halo | 0.34 | 0.118 | 0.134 | less sharpened |

Sharpness and halo point the same way in **all four** submissions, which overturns an
earlier "sharpness does not separate anything."

**It is still not a gate and the arithmetic is why.** AUC 0.65 means that given one refused
and one accepted file, the refused one is softer about two times in three — medians 1.19
against 1.11 px on a scale whose pass mark is **1.70**. **Any threshold tight enough to
catch those 58 would discard most of the 128.** And the signal evaporates where it would
matter: among the 40 near-identical pairs that went opposite ways, the refused twin was
softer **23 times of 40** (p = 0.22).

**Use it as a tiebreak between two frames of one scene. Nothing more.**

### Blown highlights: advisory, 2 for and 1 against

The worst-clipping file in one batch, at 0.613%, was one of only two flagged for highlights
and was its only quality refusal; the second flagged file was later refused too. Then a
third flagged file was kept over a stated risk and **accepted**.

**Three files is not a rule.** It stays advisory. Promoting it would repeat the black-point
mistake exactly.

### Downsizing is sanctioned, and what it does and does not fix

Adobe's editing guidance says *"Resize your photos accurately"* and *"Don't enlarge
files."* Downsizing is an approved operation, not a trick.

Source: `help/Do's and don'ts for selecting and editing photos` →
https://helpx.adobe.com/stock/contributor/help/editing-dos-and-dont.html

The physics: softness measured as an edge rise distance **in pixels** is a property of the
sampling, so halving the linear dimensions roughly halves the rise distance while the scene
content is unchanged. A 50 MP file rendering a step edge over 2.8 px becomes a 12.5 MP file
rendering it over about 1.4 px — pixel-limited, and comfortably over the 4 MP floor.

**But it only fixes global softness.** It does nothing for **thin depth of field** (the
out-of-focus parts are still out of focus, just smaller), **motion blur** (directional, and
it survives scaling), a **legible wordmark** or a **recognizable face** (the 4 MP floor
arrives before the problem goes away), or anything in the other refusal families. **No
amount of resampling removes a logo.**

**And it does NOT reduce grain.** That claim was measured and struck: sweeping three grainy
frames to the floor barely moved the number and often raised it, and the direction depends
on the resampler — the same frame at scale 0.7 reads 4.38 under Lanczos, 4.94 under a box
filter and 2.52 under bilinear. **A quantity that triples with the kernel is not measuring
the file.**

**No delivered batch has ever needed resizing for sharpness.** Treat a proposed downsize as
a claim that needs measuring, not a default repair.

## Review process facts worth knowing

- Content can be edited in the portal before submission and after approval, but **not while
  it is pending moderation.**
- **The CSV `Category` column is ignored.** Adobe's own auto-tagger assigns a category the
  moment a file lands, and only the per-file dropdown overrides it. Measured on 12 files.
  See `metadata-and-csv.md`.
- **Adobe reads title and keywords from embedded XMP and IPTC as well as from the CSV**,
  which is why the build step writes both — and why skipping the embed put a validated CSV
  in the portal beside the wrong titles.
