# The QC harness: what each number means

`harness/qc.py` simulates the part of Adobe's review that is mechanical. It cannot simulate
the part that is judgment, so it is deliberately split into two tiers and the verdicts mean
different things in each.

```bash
python harness/qc.py --src <folder> --out <folder> [--jobs 2] [--limit N] [--no-derivatives]
```

Outputs into `--out`: `qc.json` (the full record per file), `qc.csv` (a flat table), and —
unless `--no-derivatives` — previews, 100% crops centered on the sharpest region, and contact
sheets. **Sources are opened read-only.**

**Use `--no-derivatives` and write previews to a scratch folder** if the repository is meant
to stay free of images. Several hundred megabytes of preview accumulate otherwise.

## Verdict vocabulary

- **FAIL** — a published Adobe limit is missed, or a Tier 2 metric is past the point where
  the problem is visible at 100%. Do not ship a FAIL without a stated reason.
- **FLAG** — worth a human look. **Most FLAGs ship.** On one batch, 31 of 41 shipped files
  carried at least one FLAG and the batch kept 76%.
- **PASS** — the metric found nothing, **including the case where there was not enough
  evidence to judge.** A PASS is not a certificate.

`grade(value, good, marginal)` gives PASS at or below `good`, FLAG up to `marginal`, FAIL
beyond. `focus_coverage` inverts it, because higher is better there.

## Tier 1: hard gates

Straight from Adobe's published requirements. **Not tunable.**

| Check | Rule |
|---|---|
| `resolution` | FAIL outside 4 to 100 MP |
| `file_size` | FAIL above 45,000,000 bytes, FLAG above 40 MB |
| `color_space` | FAIL unless sRGB, **verified three ways** |
| `filename` | FLAG above 30 characters |

**Color space is verified three ways on purpose, because any one of them lies.** PIL will
report a converted file as sRGB while `ExifIFD:ColorSpace` still says Uncalibrated and
`XMP-photoshop:ICCProfileName` still says ProPhoto RGB. The gate reads the **ICC profile
description**, the **EXIF tag** and the **XMP tag**, with exiftool and never with PIL, and
all three must agree.

The 40 MB FLAG exists because **an sRGB re-export makes a file bigger** — about 8% measured,
which on the largest file in one batch left under 1 MB of headroom.

## Tier 2: the reviewer simulation

**Every threshold below is an estimate.** They come from the physics of sampling plus
calibration by eye against 100% crops, and each carries a provenance comment in `qc.py`.

**Where real outcomes exist, they are quoted below — and they mostly say the thresholds are
not the problem.** Read `evidence-standards.md` before moving any of them.

### `acuity`: edge rise distance, in pixels

**The numeric definition of "sharp at 100%".** For a step edge blurred by a Gaussian of
width sigma, the peak of the derivative is `A / (sigma·√(2π))`, and the 10-to-90-percent
rise distance is `2.563·sigma`. So from the step amplitude and the steepest derivative you
can recover the rise distance **without knowing anything about the lens.**

**The check grades `acuity_p10`, the sharpest decile of measured edges, not
`acuity_median`.** Both are in the record and **the median reads roughly 0.3 to 0.5 px higher
on the same file**, so quoting the wrong one turns a clean PASS into an apparent failure —
that mistake once cost a pointless downsize. The decile is the right statistic because the
question is whether the frame achieves critical sharpness *somewhere*; `focus_coverage`
answers how much of the frame is sharp.

Thresholds: **PASS at or below 1.70 px, FAIL above 2.40 px.** About 1.0–1.5 px is pixel- or
diffraction-limited, which is as good as the sensor can do. Above roughly 2.5 px the
softness is visible at 100%.

**`acuity_target_after_resize` is 1.45**: when recommending a downsize, scale so the
predicted rise lands there, then check the result still clears 4 MP.

**The measurement only works on real step edges, so there is a filter and it is
load-bearing.** A profile is kept only if its amplitude exceeds 22 levels, its derivative is
non-degenerate, and its `stepness` — the end-to-start difference over the full amplitude
range — exceeds 0.72. **Without that filter, ordinary texture gets modelled as a blurred
edge and the numbers are nonsense.**

**Against outcomes:** see `acceptance-rules.md`. Short version — real but weak (AUC 0.65),
consistent in direction across four submissions, and **far too weak to gate on**: any
threshold tight enough to catch the 58 refusals would discard most of the 128 acceptances.
**Use it as a tiebreak between two frames of one scene.**

### `focus_coverage`: how much of the frame is in focus

Acuity asks "are the sharpest edges sharp". This asks "is the sharp area large enough",
which Adobe cites as a distinct cause. A portrait-style frame of a monument with everything
behind it dissolved can have perfect acuity and still read as a focus miss.

**It is contrast-invariant by construction, which took one rewrite to get right.** Per tile,
`mean|Laplacian| / mean|gradient|` is proportional to `1/sigma` and the contrast term
cancels. The first attempt used raw acutance, which scales with contrast, so a genuinely
sharp low-contrast region scored as blurred: a 24 mm f/7.1 frame with everything in focus
came out at **30% coverage.** With the invariant index the same frames read 0.94 to 1.00.

Coverage is the fraction of textured tiles whose index is within 60% of the frame's own
peak. Tiles count as textured at `std > 6.0` and `grad > 1.2`.

Thresholds: **PASS at or above 0.55, FAIL below 0.32.**

### `noise_luma`, `noise_chroma`: BROKEN. Do not trust

Nominally sigma in 0–255 units estimated in the flattest tiles.

**It does not work.** Across 48 files it returned only three distinct values: 0.00 on 38,
1.48 on 8, 0.59 on 1. **It reported 0.00 for an ISO 12800 frame** whose true flat-tile sigma
is 7.0 — and Adobe refused that frame for quality.

**The defect:** it picked measurement tiles by raw standard deviation, `std > 0.35 & std <
7.0`. **Raw std includes the noise**, so in a noisy frame the selector preferred the noisiest
tiles and then measured the JPEG quantisation floor.

An early version returned 0.00 everywhere because the flattest tiles it picked were
degenerate. **That was patched, the symptom moved, and the underlying defect survived.**
Treat any noise reading of exactly 0.00 as "not measured".

### `noise_immerkaer.py`: the working replacement

Immerkaer's convolution with the 3×3 kernel `[[1,-2,1],[-2,4,-2],[1,-2,1]]` over the flattest
5% of 96 px tiles, where **flat means flat AFTER a Gaussian blur of sigma 3**, so tiles are
ranked by remaining *structure* rather than by raw std. **That one change is the whole fix.**

**PASS at or below 1.20, FAIL above 3.00** on luma.

Two things it taught that ISO could not:

- **A shot-noise guard is required, or stone texture reads as grain.** Sensor noise scales
  as √ISO, so anchored on one frame with a known verdict, expected sigma is
  `0.0636·√ISO`. **Measured-over-expected above 2.0 means texture, not noise.** Three
  granite blocks at ISO 125–160 measured 2.15 to 3.41 — a fail on the raw number and 3 to 5
  times the physics — and the 1:1 crops show mineral speckle in perfectly sharp stone.
  Genuinely noisy frames sit at 0.8 to 1.4 times expected. **Weathered stone is most of this
  kind of archive, so the guard is not optional.**
- **Stitched panoramas measure far quieter than their ISO implies** — median **0.20** of
  expected against 0.83 for single frames, with one ISO 2000 panorama reading 0.43 where a
  single frame would read 2.84. A stitch averages *independent* exposures where frames
  overlap, which is the condition the textbook averaging argument actually needs, and the
  result is then downsized under the 100 MP ceiling.

**Resampling a single frame does NOT do this and does not reduce grain.** See
`acceptance-rules.md`.

### `highlights`, `shadows`: clipping as a fraction of all pixels

Highlights **PASS at or below 0.30%, FAIL above 1.20%.** Shadows **PASS at 1.50%, FAIL above
4.50%.** Shadows are looser because a deep black is a legitimate choice and a blown highlight
rarely is.

**Advisory, at 2 refused against 1 accepted. Three files is not a rule.** The worst-clipping
file in one batch, at 0.613%, was its only quality refusal; the second flagged file was later
refused too; then a third was kept over a stated risk and accepted.

Worth knowing how absent this usually is: across 76 files in three consecutive batches,
**blown highlights never exceeded 0.0030%** — and the frame that was actually refused for it
measured 0.613%, **two hundred times larger.** When reporting a highlights flag, say the
number, not just the flag.

### The check that was added and then deleted: `black_point`

`qc.py` briefly carried a `black_point` check on `luma_p01`. **It is recorded here because
the next person to notice that refused frames look hazy will otherwise rebuild it.**

Full autopsy in `evidence-standards.md`. Short version: it passed every test available on
one round and measured **AUC 0.48 pooled, 0.53 within one submission, 0.35 within another —
the sign reversed** on four times the data.

### `white_balance`: neutral-pixel Lab cast

**Capped at FLAG. It can never fail a file, by design.** The metric reads the color of the
least saturated pixels, and on warm limestone or golden-hour stone **those pixels are
genuinely warm, not miscorrected.** It fired on 52 of 172 files in one batch, every one
correctly exposed and correctly balanced, and on 19 of 39 in another where every frame is
warm stone. Thresholds 5.0 and 9.5 Lab units, advisory only.

### `saturation`: neon pixels

The fraction of pixels both very saturated and very bright. **PASS at or below 1.0%, FAIL
above 4.0%.** Catches the over-vivid look that reads as amateur processing.

One file shipped over this at 4.08% against the 4.00% line — ripe fruit in bright sun beside
a red-on-yellow card — **and was accepted.** That saturation is what the subject looks like.

### `chromatic_aberration`: median red-versus-blue edge offset

**PASS at or below 0.45 px, FAIL above 0.90 px.**

### `sharpening_halos`: overshoot as a fraction of step amplitude

**PASS at or below 0.160, FAIL above 0.260.** Recalibrated once, and the story is
instructive: at the original setting **every file in one batch failed** at 0.095 to 0.135, so
a 100% crop was opened and inspected, **no halo was visible**, and the thresholds moved.
Ordinary in-camera sharpening sits at 0.10–0.14 and is invisible; halos become objectionable
above about 0.25.

The geometry also had to be fixed: a window maximum picked up unrelated detail on non-step
edges and **reported 75% overshoot.** It now measures only in the ring 1.5 to 3.5 px from the
edge, against a plateau sampled 4.5 to 6 px out.

### `recompression`: JPEG 8 px grid signature

A ratio where 1.0 means no grid. **PASS at or below 1.06, FAIL above 1.15.** Detects a file
saved repeatedly at mediocre quality. `jpeg_quality()` separately estimates encoder quality
from the luma quantisation table using the IJG scaling relation, which is how you tell a 98
from a 78 without the original.

### `tilt`: BROKEN on scenes with no true verticals

**PASS at or below 0.45°, FAIL above 1.00°**, and nothing is judged below
`tilt_min_evidence` of 0.045 straight-line support.

**The important part is the physics.** A true frame rotation shifts the horizontal and the
vertical edge references by the **same** angle. When the two estimates disagree, what you are
seeing is **perspective convergence from pointing the camera up**, and rotating the frame
would make it worse.

The first implementation lacked this test and recommended rotating two frames by 1.25°; a
grid overlay showed converging verticals from an upward angle at a skyscraper.

**It is still wrong on long-lens scenes with no true verticals.** It called a level frame a
−2.00° rotation **with both references agreeing** — a 300 mm view down a receding row where
the dominant lines are perspective, not horizon. It fired on 18 of 39 files in one batch and
9 of 29 in another, and `converging_verticals` was true on every frame inspected.

**Never straighten without checking the result by eye.** `straighten.py` once turned a level
frame 2° crooked and it shipped on the strength of a re-measured number.

### `dust`: sensor spot candidates

**FLAG at 8 or more blobs.** The detector requires a smooth 21 px neighbourhood, a blob size
of 4 to 150 px, an aspect ratio at or below 2.2 and a fill factor at or above 0.45.
**Without those constraints a difference-of-Gaussians detector reported 1,317 blobs on a
frame of textured stone.**

## Scene grouping and the three-variation cap

**Capture-time gap is the primary signal**, at `scene_gap_seconds` 330, resolved with
union-find. Perceptual dHash is used only to merge across a longer pause.

That ordering was the fix for a real failure: **a dHash-only threshold produced 39 scenes
from 39 files**, which is to say it found nothing — and that detector cannot fire at all; see
`skipped-steps.md`.

**But time-only grouping breaks completely on a trip shot while walking**, giving 94 "scenes"
with one of them 104 frames across 30 minutes. **Use `scene_group.py`**, which chains on
whole-frame similarity with time as a guard only, and deliberately does not split on a camera
swap.

`variations_per_scene` is 3, and the report names which scenes are over cap.

## Repair classification

`qc.py` sorts each file's problems by **who can fix it**, which is the difference between a
hold and a drop.

- **`AUTOMATIC`** — `color_space`, `filename`, `file_size`, `tilt`, `recompression`. Fixable
  without going back to the RAW.
- **`RAW_REEXPORT`** — `highlights`, `shadows`, `white_balance`, `saturation`,
  `sharpening_halos`, `noise_luma`, `noise_chroma`, `dust`.
- **`resize_or_reexport`** — the above plus `acuity`.
- **`unfixable`** — in practice a focus or motion problem that no processing recovers.

## Companion scripts

| | |
|---|---|
| `check_registry.py` | **What every check is worth, as data the gate reads.** Status, evidence and date per check, plus a canary naming a file with a known answer. **A suppression must name what replaced it**; `--verify` refuses a registry where one does not. It replaced a private dict inside the gate that silently dropped results. |
| `separation.py` | **Run before touching any threshold.** Asks whether any metric separates refusals from acceptances, and prints the band two identical groups reach by luck at the sample size in hand. **Allowed to answer "nothing separates them".** |
| `randomness.py` | **How much of a verdict is reproducible at all.** Within-scene agreement against a shuffled null, plus the two tests that rule out hidden de-duplication and the weak pixel signal. Answered **1.00**. Re-run every round. |
| `noise_immerkaer.py` | The working grain estimator. **Read its docstring before trusting any grain number.** |
| `ocr_scan.py` | Tesseract over half-resolution overlapping 1500 px tiles with `--psm 11`, keeping words at confidence ≥ 62 and length ≥ 3, reporting anything ≥ 28 px in original pixels. Its stdout is captured as **bytes** and decoded with `errors="replace"`, because the default Windows codepage cannot handle what tesseract emits. **Pass `-o out/<OUT>/ocr.json`** — the gate looks there. |
| `fit_limits.py` | Resizes under the 100 MP and 45 MB ceilings by **measuring the encoded size, not predicting it** — which is why it does not stop at the first guess. Spends pixels only when it must: across eight repairs, seven kept full resolution. **Makes no claim about grain.** |
| `pick_best.py` | Of two or three goes at the same picture, which is sharpest. **Phase correlation**, not similarity: confidence says whether it is the same scene, shift says whether the camera stayed put — and the shift is also a *correction*, so a recompose stays comparable. **It verifies its own alignment and declines to pick when registration fails.** |
| `focus_rank.py` | The AF survey the three scene/pick/people scripts read, plus the **first, failed** ranking attempt. Read its docstring before trying a fourth approach. |
| `people_scan.py` | YuNet faces, sized against the measured bands. **Needs a model file; see the README.** Built, measured, then set aside: frescoes, terracotta and warm sandstone read as skin, and it also found a cat. |
| `screen_drop.py` | Re-runnable screen for each new drop of candidates: color space three ways, the size gates, the scene cap, filename collisions against your own verdict record, OCR, previews, and **which files are NEW since the last snapshot** so an added file cannot be skipped. **IT CANNOT PUT A FILE IN THE SHIP BUCKET** — it only ever moves files down. |
| `fix_color_space.py` | **Converts the PIXELS from a wide-gamut profile to sRGB in place.** See the `fix-color-space` skill. **Re-tagging is not converting and alone makes it worse.** |
| `portal_verdicts.js` | How to read verdicts out of the contributor portal. See `moderation-mechanics.md`. |
| `make_plates.py` | Review plates and labeled contact sheets. **Burns the filename into every cell.** |
| `verify_batch.py` | Run on every built folder: diffs embedded metadata against the CSV, checks color space three ways, and checks the byte, pixel, filename and GPS gates. |
| `write_gps.py` | Writes GPS from a timeline match into EXIF and XMP, with `--verify` reading it back. **The camera's UTC offset must be found by geographic scoring, never by the match's time gap** — that gap is flat across offsets and will confirm any offset at all. |

## Two facts about raw files that cost time to establish

- **A Canon CR3 carries a FULL-RESOLUTION embedded JPEG**, so no raw decoder is needed for
  measurement. It is camera-processed, but every frame of one burst gets identical
  processing, so a *ranking* is unaffected.
- **Some mirrorless raws embed only a small preview** — one is 1616×1080, a scale of 0.30,
  which puts a one-pixel focus difference below the measurement floor. Those are **refused
  rather than measured on a number that cannot be stood behind.**
- **The camera's focus point is in the file** for 98% of frames, and on one brand it is
  **center-relative**, so `(0,0)` is a genuine center-focus shot and **not missing data.**
  Misreading that cost an hour. **599 of 2,863 frames focused off center** — which is the
  measured case against using a center crop: it would measure the wrong part of the picture
  on one frame in five.
