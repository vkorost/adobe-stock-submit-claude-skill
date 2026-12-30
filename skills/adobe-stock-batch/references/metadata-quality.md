# Titles and keywords: house style, and what each lint means

`harness/metadata_lint.py` enforces the mechanical half. The rest is judgment and is
written down here so it does not have to be re-derived.

## What these checks can and cannot claim

**No file in 633 has ever been refused for metadata quality.** So not one threshold here is
calibrated against an Adobe verdict, and **none of them predicts acceptance.** They enforce
house style and basic discoverability.

That is exactly why **only exact, mechanical conditions BLOCK** and everything requiring
judgment WARNs. A lint that blocks on a judgment call is a tax, and it is harder to notice
than a missing check because it looks like rigour.

## Hard limits

| Field | Limit | The catch |
|---|---|---|
| Title | **64 BYTES**, not 70 | Adobe's CSV accepts 70, but the title is also written to `IPTC:ObjectName`, a 64-**byte** field, and **exiftool truncates it silently.** A 65-character title goes into the CSV whole and into the file cut short. **Only an embedded-versus-CSV diff ever catches it.** |
| Keywords | 49 | Adobe's page says 50; use 49 as margin against an off-by-one. |
| Filename | 30 chars | Rarely binding; camera names run about 12. |
| Title | **no commas** | Adobe's own rule and the CSV parser's. |

## House style for titles

- **Name the thing, then place it.** Buyers search the proper noun. "Bronze age tower near
  <town> in <region>" beats "Ancient stone tower".
- **Never claim an identification the evidence does not support.** Confirm a place against
  that file's own GPS where there is GPS; where there is none, it comes from the owner. If
  neither can pin it, **title by region.** Irrelevant metadata is its own refusal reason.
- **"GPS present" is not "GPS precise".** On one batch, two frames of the same five columns
  53 seconds apart had coordinates **500 m** apart. GPS confirmed all three site names at
  site scale, 10–20 km apart, and was worthless within a site. **Never title from a
  within-site coordinate.**
- **Three survivors of one scene need three genuinely different titles.** Shared metadata
  across similar frames is itself a similar-content trigger. **Exact-match uniqueness is
  not enough:** two titles that are the same words reordered — "Rows of stone seating in
  the theater at X" and "Stone seating rows of the X theater" — pass it and should not.
- **US spelling**, and **put BOTH spellings in the keywords.** On one batch 14 titles used
  "theatre" while "theater" appeared in **no keyword list at all**, so the largest market
  could not find those files.
- **Never name the institution.** No "museum", no "collection", no institution name.
  Naming the museum is what lost three frames on IP; the narrowed rule that replaced it has
  gone 9 for 9.
- **Never name a modern artist or architect.** Adobe's artist-name policy names a famous
  architect among its own examples. See `metadata-and-csv.md` for why that policy reaches
  camera work despite sitting in the generative-AI tree.
- **No hedges.** No "probably", no "possibly", no question mark. **If it is uncertain,
  title by region** — that is what uncertainty looks like in a title.
- **Name the objects, not the venue.** When the owner's own caption names an institution,
  the title names what is depicted and the region instead. **The caption identifies the
  place; the rule decides the wording.** That is the division working, not a conflict.

## House style for keywords

- **The place leads, and the first ten carry the search weight.** On one batch a helper put
  descriptors first and buried the site name at position 4–7 on 23 of 37 files.
- **FIVE place terms, not ten.** A ten-term place block put **7 of the first 10 keywords
  identical across every frame of one site**, and identical metadata across similar frames
  is itself a similar-content trigger. Cutting to five dropped the shared share of the
  first ten to five and brought counts into band. **The place still leads, which is the
  point of the block.**
- **24 to 32 is the working range.** A convention, not a rule. **Do not pad toward 49 with
  weak synonyms** — irrelevant keywords are an actual refusal reason, while a count of 22
  is only an advisory. **Shipping at 22 beats padding to 26.**
- **Every keyword must be defensible as actually depicted.** Not aspirational. "Serenity",
  "wanderlust", "majestic", "timeless" describe a feeling, not a thing in the frame.
- **Do not name what you cannot identify.** Fish on a market stall are "fresh fish" and
  "fish market", not a species guessed from a photograph. "Amphitheater" on a Greek theater
  is simply wrong — an amphitheater is a Roman oval arena.
- **Include the buyer filters that are TRUE of the frame**: `no people`, `horizontal` or
  `vertical`, `outdoors`, `daytime`. **A frame with visible figures does not get `no
  people`** — on one batch seven files correctly omitted it because they hold people at
  60–110 px of whole body. Claiming "no people" on a frame with people is wrong metadata,
  and wrong metadata is its own refusal reason.
- **Re-check orientation after any crop.** A crop can turn a landscape into a portrait —
  one did, 38.3 MP to 26.0 MP — and buyers filter on it.
- **No technical metadata.** No camera model, no focal length, no f-number.
- **Lead with the word a buyer types**, which is not always the word in the owner's
  caption. Two adjacent place names can share one UNESCO inscription while only one of them
  is what anybody searches. **A caption is a seed, not a keyword strategy.**

## What each lint means

**BLOCK** — exact conditions only:

| | |
|---|---|
| `banned term` | museum, collection, gallery, a hedge, "in the style of" |
| `title too thin` | fewer than four words |
| `title names no declared place` | no place from the items module appears in it |
| `title is place only` | fewer than two content words outside the place name |
| `duplicate keywords` | the same word twice in one list |
| `keyword count outside 15-49` | |
| `non-ASCII in title` | |
| `identical title word set` | same words reordered |
| `identical keyword set` | two files with exactly the same keywords |
| `place not in first ten keywords` | the search weight is wasted |

**WARN** — judgment, the owner's call:

| | |
|---|---|
| `UK spelling in title` | |
| `aspirational keyword` | from a hand-kept list of ~30 |
| `keyword count outside 24-32` | advisory band |
| `near-identical titles` / `keyword sets N alike` | Jaccard at or above 0.75 / 0.90. **Single-site batches run high by nature — read the list, do not count it.** |
| `boilerplate keywords` | more than 70% of a file's keywords appear on 90% of the batch, or more than six of its first ten |
| `title words absent from keywords` | a title word nobody can search on |
| `place buried in keywords` | position 4 or later |

**Zero blocking and zero advisory is achievable** and has happened twice. Getting there the
first time took three fixes, and the useful one was the third: cutting the place block from
ten terms to five.

## "Proper noun" is never detected by capitalization

The first word of a title is always capitalized, and "Doric" is not a name. **A name here
means one declared in the items module** — a place or a named structure — which traces back
to the owner's own caption or to GPS.

That is the only definition the lint can act on, and it is the right one: it makes the check
ask **"did a human identify this?"** rather than "does this look like a name?"

## Where a model is genuinely needed

Arithmetic covers everything above. A model is needed for exactly two questions, and both
must be asked **blind** — show the plate, withhold the title, because **an agent handed a
title tends to confirm it.**

1. **Is this keyword actually depicted?** Show the frame, ask what is visible, diff the noun
   list against the keywords both ways.
2. **Is this name plausible?** Only for structures identified visually rather than from the
   owner's own caption. Ask what else it could be.

Both produce WARN lists. **Neither is ever a source of names.**

## Read every title back against its own picture before shipping

On a sheet with the title burned under the frame: `make_plates.py --sheets --labels
titles.json`.

**Four titles in one batch were wrong and all four survived per-site contact sheets, a GPS
cross-check and a review page**: a valley named 5 km from where the camera stood; a tower
named from a silhouette the geometry rules out; "steps cut into the bedrock" that are
dressed quarry faces; and an inscription attributed to the wrong civilization at a site that
carries two.

**Naming a thing and looking at the thing are separate acts, and the second one has to
actually happen.**
