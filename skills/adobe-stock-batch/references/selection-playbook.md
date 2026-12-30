# Selection: which files to keep

## The owner picks the pictures

Settled the hard way. On one batch the pipeline chose 35 frames from 522 and the owner
found four defects in ten minutes: a straighten that made a level horizon crooked, a statue
described as bronze that is stone, a frame that was the same shot as one Adobe had just
refused, and a person standing in a frame.

**Scored purely on site class, verdict, acuity and ISO, the shortlist contained two
portraits of the photographer, one of a friend, two souvenir racks and a second frame of
street art already held for copyright.** Every one of those scores well: clean, low ISO,
sharp, at a named site.

**The division that works:** the harness measures and eliminates what is provably
disqualified; the owner curates; then metadata, rights, build, validation.

**Offer a filtered pool with reasons — eliminated / flagged / clean, each with its reason
and its measurement. Never "here are the good ones."**

### What that pass catches, every time

People who need releases, the photographer and their companions, merchandise and
third-party artwork, and near-duplicates that the clock split into separate scenes.

**A contact sheet is too small to find a person.** A 150 px figure in an 8192 px frame is
3 px on a contact sheet, and one was called clean at that size. **Plates for a first pass,
1:1 crops for any decision.**

**And mark the REFUSED frames on the sheets, not only the accepted ones.** One proposal
contained a frame that was the same shot as one refused on IP days earlier, because the
per-site sheets showed the live frames and hid the refused ones.

## The scene cap does most of the cutting

**At most three variations of one photographed scenario.** Say this plainly in every report,
because it is counterintuitive and it is what takes a batch from 172 files to 41: on one
batch **104 of 172 files sat in scenes already over the cap and ZERO files had a hard
technical failure.** Quality did almost no cutting.

**So the selection problem is not "which files are good enough".** It is "which one to three
frames best represent each scene", followed by "which scenes are worth representing at
all".

### How many frames of one subject

Bounded by outcome, from one submission:

| frames sent from one scene | accepted |
|---|---|
| 1 | 14 of 15, **93%** |
| 2 | 14 of 20, 70% |
| 3 | 3 of 6, **50%** |

**One or two frames per distinct subject, and as many distinct subjects per place as the
place really has.** One walled town yielded eight subjects from 29 eligible frames; one
necropolis yielded three.

**The cap binds on the SUBJECT, not the site and never the clock.** One submission sent 14
frames of a single walled town and drew **zero** similar-content refusals — a street, a
facade, a marina and a rampart are four subjects. But **the automatic check does not weigh
variety**: eleven frames of one theater, genuinely varied — two overalls, the stage building
at three distances, two frieze details, a doorway from both sides — is still eleven frames
of one theater, and that scene lost files.

### And a capture-time gap is not a scenario boundary

A five-minute pause spent swapping camera bodies split one visit into two "scenes" and let
the per-scene cap allow two frames from each. **Time-only grouping also breaks completely on
a trip shot while walking:** it gave 94 "scenes" on one trip, one of them 104 frames across
30 minutes, because the photographer walked and shot continuously for half an hour.

**Content grouping is required, not an optional refinement.** `scene_group.py` chains on
whole-frame similarity with time only as a guard, and deliberately does **not** split on a
camera swap.

## How to work a scene that is over cap

1. **The frame where the subject is most completely and frontally shown**, because that is
   the one a buyer can actually use.
2. **A detail frame**, if the carving, inscription or masonry is interesting on its own.
3. **A wider contextual frame**, if it adds the site rather than repeating the subject.

Three frames answering three different questions are defensible as three variations. Three
frames from three steps along the same wall are **one variation photographed three times**,
and they invite the refusal together.

Then write three genuinely different titles. **Shared metadata across similar images is
itself a similar-content trigger.**

## Duplicates: nominate mechanically, decide by eye

**Capture time plus focal length nominates a CANDIDATE. It never identifies a duplicate.**

Run mechanically over one batch, same-orientation and same-focal-length within 330 s
produced **30 candidates and exactly 2 were real**; the rest were coincidences across
different subjects. In another batch **the shortest gap of all — two seconds, same focal
length, same orientation — was two completely different subjects.** On a third, five
nominated pairs all survived inspection: two orientation pairs, two different ends of the
same wall, and a 7-second pan to a genuinely different composition.

**A portrait/landscape pair is NOT a duplicate.** Photographers shoot a subject both ways on
purpose, because **buyers filter on orientation** — which the pipeline already knows, since
it writes `horizontal` and `vertical` into every keyword list. Three frames were once pulled
as near-duplicates and had to be put back; all three were the portrait half of a pair.

**Compare the framing before pulling anything. Flag and ask; never auto-remove.**

**One hope that was tested and failed:** opposite orientation does **not** protect a frame
from the automatic similar-content check. One of those three restored portrait frames was
later refused as similar content, with accepted frames two and three numbers away. **Keep
shooting both; expect the machine to take one.** The commercial reason stands; the dodge
does not.

## A DELIBERATE TEST FILE MUST BE THE ONLY FRAME OF ITS SCENE

Rights questions get settled by shipping one frame as a stated test and reading the verdict.
**That only works if the automatic check cannot kill the file first.**

It has been paid for three times:

- A frame carrying the whole modern-sculpture question came back **SIMILAR CONTENT**,
  answering nothing.
- A frame cropped specifically to remove two visitors died the same way, so the crop work
  bought nothing.
- A frame sent to ask whether an anonymous residential facade needs a property release came
  back on **QUALITY**, which says nothing about the release question.

**Before shipping a test, count its scene-mates in the same batch. If there is more than
one, the test is not a test.** And a refusal on the wrong cause answers nothing, which is
the same failure from a different direction. **A question worth one file is worth staging
properly** — and if the question is worth a whole batch, see rule 3 in
`reviewer-variance.md`.

## Traits to score on, ranked

1. **A famous, nameable subject buyers search by name.** A specific artwork, monument or
   site. The strongest single predictor in portfolio sales data.
2. **Clean, frontal, catalog-style composition.** For sculpture: the subject fills the
   frame, or sits isolated against a plain background.
3. **Fill-the-frame detail** of inscriptions, glyphs, reliefs and frescoes.
4. **Wide establishing views of iconic sites**, ideally from elevation, with clean sky.
5. **Technically clean**: sharp at 100%, low grain, no blown highlights, level verticals.
6. **People absent**, or too small and incidental to be recognizable.

## Down-rank regardless of how clean the file is

- **Generic landscapes, sunsets and skylines.** Most exposed to AI generation and to free
  stock.
- Generic urban scenes and streets.
- Commodity beaches, marinas and crowded shorelines.
- Near-duplicates and crowded frames.

**What sells, measured over one mature portfolio's lifetime download history: named
antiquities, sculpture and museum objects, shot clean.** Not landscapes. Not skylines. A
handful of generic frames also sell — a lake with a canoe, an empty field, food — but they
are the exception and not a strategy.

Note the uncomfortable implication and do not hide it: **the best-performing category is
also the one carrying the museum-object and cultural-heritage questions.** See
`rights-and-restrictions.md`.

**And "what sells" is a different question from "what gets accepted."** The categories that
survive moderation best are open, dry, uncluttered ancient stone in good light; the
categories that sell best are named antiquities and sculpture, which are frequently indoors.
**Say which question is being answered.**

## Predict a batch, never a file

**Within a site, which individual frame gets refused is a coin** — measured at 1.00, with
only 16–19% of the outcome explainable by anything at all. Three consequences for
selection, and they are freeing rather than depressing:

- **Do not agonise over which three frames of a scene to keep.** The verdict will not reward
  the choice. Pick on composition — which is the owner's job anyway — and move on.
- **Do not hold a frame back because a metric is marginal.** A FLAG is information for the
  owner, not a reason to drop.
- **Quote a batch's expected yield, never a file's odds.** "This one looks likely to be
  refused" is not supportable about any individual frame.

**Where the effort does pay: subject and rights.** The largest effect ever found was a
roofed excavation losing 9 of 11 frames on IP because of a modern canopy and walkway —
visible before upload, invisible to every quality metric.

## Report the drop honestly

A report that says "41 selected" without saying why 131 were not is useless for the next
batch. **Give the mechanism:** how many scenes, how many files sat in over-cap scenes, how
many were cut on subject rather than quality, and how many had a real technical or rights
problem.

That is what makes the next batch better, which is the only durable improvement available.
