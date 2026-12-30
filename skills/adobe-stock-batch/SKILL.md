---
name: adobe-stock-batch
description: Prepare, check and package photographs for Adobe Stock submission. Use whenever a folder of candidate images is pointed at, or when Adobe Stock, microstock, stock titles or keywords, the contributor portal, a file being accepted or refused, model or property releases, or a moderation verdict come up. Also when revisiting a QC threshold or diagnosing a refusal.
---

# Adobe Stock batch submission

## The one instruction

```bash
python harness/batch_preflight.py --items <items_module>
```

**A batch is not ready until that exits 0.** It is not a report; it is a refusal. 20
blocking checks. Never call a batch ready on any other basis — not "the CSV validates",
not "qc.py passed", not a reading of the folder.

It exists because a batch once reached the Adobe portal carrying the photographer's own
Lightroom titles and zero keywords. The CSV was correct and validated. The metadata had
never been written into the files, and the one instrument that diffs embedded against CSV
was never run. **Adobe reads the metadata embedded in the file as well as the CSV**, and
the embedded copy is what the contributor sees in the portal. Two instruments built for
exactly that failure were both bypassed, because the checklist lived in someone's head.

Everything below is how to get the gate to pass.

## Scope, and one honest warning

This package is for deciding which of an **existing** archive can be sold as stock, and
for packaging it correctly. It is not a revenue program and should not be pitched as
one.

**Read `references/reviewer-variance.md` before promising anyone a rate.** Measured over
633 submissions on one contributor account, a human reviewer accepts about **97%** of the
work that reaches them — and **two submissions out of seventeen were taken almost
entirely by a single reviewer applying a far stricter standard.** The average is good and
the variance is enormous, and the variance is not something any amount of preparation
touches.

## Division of labour

**The owner picks the pictures.** The harness measures and eliminates what is provably
disqualified; the owner curates; then metadata, rights, build and validation.

Proposing a selection on aesthetic grounds was tried on one batch and abandoned: scored on
site, verdict, acuity and ISO, the shortlist contained two portraits of the photographer,
one of a friend, two souvenir racks and a second frame of street art already held for
copyright. Every one of those scored well. See `references/selection-playbook.md`.

**Offer a filtered pool with reasons, never a finished selection.**

## Non-negotiables

- **Never click Submit in the portal. Never automate login, cookies or CAPTCHA.** Reading
  your own verdicts out of a page you are already signed into is fine, and
  `harness/portal_verdicts.js` is how. Submitting is a person's decision.
- **RAW originals and staged intake folders are read-only.** Repairs go to a sibling
  folder.
- **Never mark content as AI-generated unless it is.** And read the filenames: a
  generative upscaler leaves its mode in the name, and that makes the file a declaration
  question rather than a quality one. **A filename can carry a compliance fact.**
- **Never delete a staged file.** Move it to a named side folder and say where.
- **No credentials in code.** Nothing here needs any.
- **Keep `--jobs` at 2.** Higher pinned every core and made one machine unusable, and
  `ProcessPoolExecutor` children outlive a killed parent.

## The order of work

Each stage is a real command. The gate checks that each one actually happened.

| | | |
|---|---|---|
| **1. Intake** | `exiftool -json` in ONE process | Color space, size, MP, GPS, existing titles and captions. **Read the color space before anything else**: a wrong export profile is the only condition ever observed that *guarantees* refusal, it is invisible on screen, and one Lightroom preset shipped ProPhoto RGB three separate times. |
| **2. Repair** | `fit_limits.py` | Anything over 45,000,000 bytes. It measures the encoded size rather than predicting it, which is why it does not stop at the first guess; eight files were fitted this way and seven kept every pixel. |
| **3. Look** | `make_plates.py`, filenames burned in | **Look at the output, not the numbers.** Two of three burst detectors produced confident, plausible, wrong JSON and both were caught only by drawing frames side by side. |
| **4. Measure** | `qc.py --jobs 2 --no-derivatives`, `noise_immerkaer.py`, `ocr_scan.py -o out/<OUT>/ocr.json` | Read `check_registry.py` before believing any result: four checks are documented broken and still run. Measure grain with `noise_immerkaer.py`, **never** with `qc.py`. |
| **5. Rights** | crop at 1:1 and measure | The most valuable pass in the whole pipeline, and the only one with a large measured effect. See `references/rights-and-restrictions.md`. |
| **6. Duplicates** | time + focal **nominates**, pixels decide | A portrait/landscape pair is NOT a duplicate. Run mechanically over one batch, same-orientation-same-focal within 330 s produced 30 candidates and **2 were real**. **Flag and ask; never auto-remove.** |
| **7. Titles and keywords** | an items module | `examples/items_module_template.py`. See `references/metadata-quality.md`. |
| **8. Lint** | `metadata_lint.py --items <module>` | Blocks on exact conditions only. |
| **9. CSV** | `write_csv.py --items <module>` | Refuses to write a bad one. |
| **10. EMBED** | `embed_metadata.py --items <module>` | **The step that was skipped.** Writes the title into all four title-like fields and the keywords into IPTC and XMP, then reads them back and diffs. |
| **11. THE GATE** | `batch_preflight.py --items <module>` | Exit 0, or the batch is not ready. |
| **12. Notes** | `REVIEW_NOTES.md` in the batch folder | The gate requires it. Record what was decided and why, especially anything shipped over a flag and whose decision that was. |

Then, after upload: **count the portal against the CSV.** One number. Two files on two
separate trips silently never went up, and nothing else would have caught either.

## Standing decisions, not to be re-opened

| | |
|---|---|
| **The gate blocks on the measurable, warns on judgment** | Blocking on advisories would make every warm-stone white-balance flag a stop, and an instrument enforcing a rule nobody holds is worse than a missing one, because it looks like rigour. |
| **Output lives in place** | Embed into the exported JPEGs, CSV beside them, upload from there. |
| **Duplicates: flag and ask** | Three removals were reversed once already. |
| **Name when confident, describe otherwise** | Never guess a structure name. A wrong name costs a file to irrelevant metadata; a vaguer true name costs a little search reach. |
| **Never name the institution** | Not "museum", not "collection", not the institution's name. That rule has gone 9 for 9 since it replaced a blanket exclusion. |
| **Ask with a question and concrete options**, not prose | Put the recommendation first; say what each option costs. |

## The caption loop: the owner identifies, the pipeline phrases

The owner seeds a caption with **place plus what the thing is** — "city walls",
"necropolis", "temple of Athena". The pipeline expands it into stock phrasing, fits 64
bytes, and keeps three hundred captions consistent.

**Why this split and not another.** Every expensive metadata error on record is the same
error: **naming something that was never verified.** Five wrong titles in one batch — a
valley named 5 km from where the camera stood, a relief called a sword swallower that
shows two musicians, an inscription attributed to the wrong civilization at a site that
has two — and every one survived a GPS cross-check, thirty-three contact sheets and a
review page. **The owner was there and the pipeline was not.** Three words from them end
that whole class of error.

- **A seed is place plus what the thing is.** No adjectives, no light, no mood — those are
  visible. What is not visible is whether a pile of stone is a necropolis or a bath house.
- **Where they are unsure, they say so.** "Some Roman building?" is worth more than a
  confident guess: it is the instruction to title by region.
- **Seed once per scene, not per frame.**
- **A seed is sometimes deliberately overridden.** A caption naming an institution becomes
  a title naming the objects and the region. That is the division working, not a conflict.
- **Where no GPS exists, the seed is not a convenience. It is the only source of truth.**

## Before believing any number

Read **`harness/check_registry.py`**. It records what each check is worth, with evidence
and a date, and the gate reads it. **A suppression must name what replaced it**;
`--verify` refuses a registry where one does not.

**A check that cannot fire is worse than no check.** It has happened three times here: a
hash threshold set beyond what the hash can produce, a detector whose model file stopped
shipping, and the gate's own ISO advisory reading a tag that was never requested. All
three reported success forever. **Before trusting a new check, recreate the failure it
exists for and watch it fire.**

## Reference files

| | |
|---|---|
| `references/skipped-steps.md` | **The failure record. Read before deciding a step is optional.** |
| `references/moderation-mechanics.md` | How Adobe's review actually works: two layers, cause codes, assignment, auto-acceptance, upload caps. |
| `references/reviewer-variance.md` | **Who gets your submission can matter more than what is in it.** Measured both directions. |
| `references/rights-and-restrictions.md` | Releases, landmarks, museums, crowds, architecture. Where batches die. |
| `references/acceptance-rules.md` | Adobe's published gates and the refusal families. |
| `references/metadata-quality.md` | Title and keyword house style, and what each lint means. |
| `references/metadata-and-csv.md` | Field limits, the CSV, categories, embedded metadata. |
| `references/selection-playbook.md` | Which files, the scene cap, and how to work a scene. |
| `references/harness-reference.md` | Metric by metric, with every threshold's provenance. |
| `references/evidence-standards.md` | **How not to fool yourself.** Null bands, second rounds, matched pairs, and the instruments that were built and thrown away. |

## What the verdicts actually support

**Subject and rights beat pixels, and it is not close.** Four batches from one trip ran
21%, 82%, 33% and 76% with identical code and thresholds. On another location, **36 files
were screened and not one failed a technical gate — every elimination was a rights call.**

**But an individual verdict is not predictable.** Within a site it measures as
indistinguishable from a coin flip, and only **16–19%** of the variance is explainable by
anything at all, site included. **Predict a batch, never a file.** Never explain a single
refusal: forty times in one trip the near-identical twin of a refused frame was accepted.

**Three mechanisms are not coins, and only three:**

1. **The automatic similar-content check**, which fires with no human attached and was the
   single largest cause on one trip — 23 of 42 refusals, two-thirds of them in scenes
   shipped over the three-frame cap.
2. **A modern structure in frame.** A roofed excavation lost 9 of 11 frames on
   intellectual property at p = 3.7e-8.
3. **Which reviewer opens the submission.** See `references/reviewer-variance.md`.

**Do not invent a fourth.**
