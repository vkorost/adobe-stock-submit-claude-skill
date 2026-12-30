# Rights, releases and restrictions

**This is where batches die.** On one city submission, 7 of 39 staged frames hit Adobe's
own named restrictions list and 12 more carried modern architectural copyright, while the
pixels were clean on every one of the nineteen. On one location, **36 files were screened
and not a single one failed a technical gate — every elimination was a rights call.**

Run this triage **before** writing any metadata. Hand-writing 30 keywords for a file that
cannot ship is the most expensive mistake in the pipeline.

## Flag, never decide

Separate three kinds of problem, because they have different owners and different
consequences. Collapsing them into one "risk" verdict destroys the information the owner
needs.

- **An Adobe gate.** The file will be refused. Drop it and say which rule.
- **An IP risk.** A judgment call about a building, a sculpture or street art. State the
  specific risk, with a measurement, and let the owner decide.
- **A law Adobe does not enforce** — a national cultural-heritage code, for instance. That
  is the owner's legal exposure, not an acceptance question. Flag it, say plainly that
  Adobe does not enforce it, and never decide it for them.

Show held items as one batch with the reason for each, not one at a time.

**And distinguish REMOVABLE from INHERENT.** A brand on a sign, a car in the foreground, a
bystander at the edge — removable, so the file is a repair job. What makes a file dead is
that **the thing Adobe objects to IS the subject**: a hotel shot as a building portrait
with its name across the facade is not rescued by cloning, because removing the name
leaves a building portrait. **Where the photographer can return to the location, a
removable cause is also a reshootable one, and a removable elimination is not a loss.**

## Adobe's Known Restrictions list is a FLOOR, not a ceiling

314 entries as last parsed: specific places, buildings and objects Adobe will not accept,
independent of local law. Cited examples include Burj Khalifa, Burj Al Arab, the Sistine
Chapel and the Louvre pyramid.

Source: `content-policies-guidelines/content-policies/Known restrictions in Adobe Stock` →
https://helpx.adobe.com/stock/contributor/content-policies-guidelines/content-policies/known-restrictions.html

**Parse it programmatically and check every batch against it**, including the entries that
look irrelevant. Re-fetch rather than trusting a cached copy; it grows.

A hit is an EXCLUDE with no appeal. No release fixes it.

**But clearing the list predicts nothing.** Four objects refused on IP on one account —
a public fountain, an Art Deco tower crown, a cathedral facade and a group of museum
statues — are **not** on the list. On that submission, 7 of 14 refusals were IP and **none
of the 7 was a listed subject.**

Two structural facts worth knowing about how the list is written:

- **It restricts by PARK and by ARCHITECT, not only by object.** One entry covers "a park's
  art" as a blanket rather than naming each sculpture; others name architects, so every
  building by that architect is implicated. **Read the entry, not the object name.**
- **A country can have exactly one entry and it can be narrow.** One country's single
  entry covers the *interior* of one building only; the exterior and the rest of the
  country are unlisted.

## A managed excavation is a modern building

**The single most expensive rights fact on record, and the largest measured effect in the
whole package.** Eleven frames of one roofed archaeological site went out in a submission.

| | |
|---|---|
| refused on **intellectual property** | **9** |
| refused on quality | 1 |
| **accepted** | **1 — the one frame with the excavation out of shot** |

Five of the nine titles named the structure themselves: *beneath the shelter*, *held by a
modern frame*, *walkway above*, *wooden walkway winding through*, *visitors on the
walkway*.

**The site name is not the trigger.** The survivor carries the same site name in its title
and was accepted, and the site is not on Adobe's list. What is protected is what has been
**built over** the site: a modern protective canopy and a raised visitor walkway are
contemporary architecture in exactly the sense that refuses modern towers.

**The control is good.** A neighbouring site — same culture, same two days, same lens, open
ground, no roof — lost **1 of 11**. The difference between the two sites is the roof.

### The rule

At a **managed, roofed or heavily built-out** site, the only frames worth submitting are
the ones that **exclude the modern structure.** Before writing metadata for any excavation,
ask: **is there a canopy, a walkway, a gantry, a handrail or a viewing platform in this
frame?** If yes, treat it as a modern building, whatever the age of what is underneath.

**And the remedy works, which was tested deliberately.** Two frames of one frieze went out:
one **cropped** to remove the canopy and one that never had the roof in it. **Both
accepted.** A third frame where the canopy was **cloned out in software** rather than
framed out was refused as similar content, so **whether software removal reads differently
from framing out is still unanswered.**

Corroborating cases: a modern metal grille across a rock-cut tunnel, refused on IP; and the
one IP refusal at the open-ground control site, which is its single frame of built-up
drystone enclosures.

**Say this when the site is famous.** A UNESCO listing, a paid concession and a
purpose-built visitor structure travel together, and where they do, expect the structure
to be the problem rather than the antiquity.

## Modern architecture, and the one finding that got contradicted

**US buildings completed on or after 1 December 1990 carry architectural copyright.** The
Architectural Works Copyright Protection Act created it; **17 U.S.C. §120(a), "Pictorial
Representations Permitted", exempts photographs of a building "located in or ordinarily
visible from a public place"**, applied in *Leicester v. Warner Bros.* (9th Cir.).

**So under US law, a tower seen from a public street is clean.** Two caveats that must be
stated with it:

1. **§120(a) covers ARCHITECTURE ONLY, never sculpture.** That is exactly why public
   sculpture is refused while the buildings around it are not.
2. **Adobe is more conservative than the statute**, in writing: *"Even if something is
   visible to the public (such as a building or mural), it may be protected."*

**The binding constraint is Adobe, not the law. Do not reassure anyone with the statute:
it does not stop a refusal.**

### Adobe's governing sentence, and its three conditions

Adobe's refusal-reasons page refuses **"Modern architecture with a unique or recognizable
design, *when shown as the primary focus*, without a release."** Three conditions, all of
which must hold. A building portrait meets all three. A wide cityscape meets two and fails
the third.

**That reading is contested by outcome and the contradiction must be recorded with it.**
On one account:

- **Supporting it:** a 1920s Art Deco crown was accepted while a different Art Deco crown
  as primary subject was refused; a modern building incidental in a wider view was
  accepted; and Adobe itself ran a Mission soliciting **"city skylines"** from "any major
  city in the world with recognizable landmarks" and stated in writing that the images
  **"don't require a release."**
- **Contradicting it:** on a later submission, **two wide waterfront cityscapes were
  refused on INTELLECTUAL PROPERTY** with no venue named, no architect named, and no
  wordmark above 15 px. A third wide skyline from the same batch was accepted — **by the
  service account, so no human judged it.**

**Both of those refusals came from a single reviewer, in a submission where place, subject
and assignee were perfectly confounded.** So the honest status is: **an open question, not
an established rule in either direction.** Treat a wide cityscape as lower risk than a
building portrait and do not promise it passes.

**The "one third of the frame" threshold circulating in contributor forums is somebody's
rule of thumb, not Adobe policy. Do not quote it as a number.**

## Artwork, sculpture and street art

Another artist's copyrighted work is not yours to license.

- **Contemporary sculpture and installations.** No statutory shelter: §120(a) is
  architecture only.
- **A modern sculpture is not anastylosis, and the distinction matters.** Re-erecting an
  ancient building puts original material back and **creates no new authorship** — which is
  why re-erected temples and colonnades ship without question. **A newly carved statue is a
  contemporary creative work**, even standing on an ancient site in unweathered marble.
  **The test is whether the modern object IS the subject**: the same group small inside a
  wide sanctuary view is a far weaker exposure than a portrait of it.
- **Street art and murals. Confirmed by refusal.** Painted public steps — a municipal
  stairway, no identifiable artist, no signature — were submitted as a deliberate test and
  **refused on IP.** Street art feels public and is not; anonymity does not help, and
  neither does the surface belonging to the town. **Adobe's own release table says
  "artwork in a gallery or a street mural" needs a release, and adds that your own artwork
  still needs one.**
- **And murals are not confined to an arts district.** On one screening pass, a large
  contemporary mural turned up on a seawall in a financial district, nowhere near the
  neighbourhood everyone was watching. **Run the mural check on every frame regardless of
  where it was shot.**
- **Paintings and artworks visible in an interior.**
- **Third-party artwork on a vehicle or a vessel** is the same problem with wheels. One
  frame carried an advertising barge with the artist's name and a call to action legible
  across it.

A work old enough to be out of copyright is a different matter, and it is the basis of
most strong-selling archive content.

## Museum objects: the narrow rule, and it has gone 9 for 9

A blanket "museum objects are EXCLUDE" was once fitted to three refusals and was **wider
than its evidence.** Re-reading those three: **two of the titles named the museum** ("on
museum display", "in a … museum") and the third showed a famous, individually identifiable
piece. **Adobe's own refusal text says protected elements "may appear in the image or in
the description, title, and/or keywords"** — so the metadata is part of what is judged.

**The four conditions, tested and confirmed:**

1. **Never name the institution** in the title or the keywords. No "museum", no
   "collection", no institution name. Title by town and by what the object is.
2. **No institutional marking in the frame** — no accession tag, label, placard or sign.
   **Verify with `ocr_scan.py`, do not eyeball it.**
3. **An anonymous object, not a famous identifiable piece.**
4. **Freely accessible ground**, entered without paying.

**The test ran on nine frames: 8 accepted, 1 refused on quality, 0 refused on IP.** It was
the best-designed test in the record and it came back clean.

**And condition 3 then turned out to be softer than written.** Two frames of a *famous,
individually recognizable* carved head on open ground, titled by site and never by
institution, were both **accepted** — as were two frames of a named mythological relief.
**So the thing that does the damage is naming the institution.** Treat a famous object on
open ground as a flag, not an exclusion.

## People and property releases

**Adobe's test is RECOGNIZABLE, not PRESENT.** Its release-requirements page lists, among
cases needing no release: *"Crowds where individual people aren't identifiable"* and
*"Back views of people with no recognizable features."*

**So the decision rests on one number, and that number must be measured at 1:1, never
judged from a contact sheet or a preview.** This has been got wrong in both directions: a
beach crowd was called recognizable when the faces measured 12–20 px, and a lone figure at
a frame edge was missed entirely. **Crop the original at 100% and look.**

### The measured face-size band

| face height, original pixels | outcome |
|---|---|
| **12–20 px** | accepted, no release |
| **22–25 px** | **a model release was demanded** (Reminder tab) |
| **28–35 px** | refused on IP |
| **~40 px** | **accepted** |
| 80–110 px | held before submission, never sent |
| 90–130 px | refused on IP |

**The extremes hold and the middle is a coin, exactly like the quality verdicts.** A face
roughly twice the size of the one that drew a release demand was accepted outright. Of 42
shipped frames carrying people on one trip, **26 were accepted against one refusal and one
release demand.** So people in frame are not the problem; a particular reviewer seeing a
particular face is.

**Measure, record the number, state the risk, and stop promising a threshold.** Promoting
28 px to a rule on this evidence would repeat the black-point mistake.

**A downsize usually cannot fix it, and that is arithmetic.** A 50 MP frame reaches
Adobe's 4 MP floor at scale 0.28, which takes a 110 px face only down to 31 px — still well
above the 12–20 px that passed. **The floor arrives before the problem goes away.** The
same shape applies to legible lettering on a hull: it stayed readable at 4.5 MP.

**With no model releases, a recognizable person means EXCLUDE or crop. There is no third
option.**

Things that are not people for this purpose: a sculpted head, a statue, a figure in a
painting, a mannequin.

On the portal's "Recognizable people or property" toggle: for a frame with no identifiable
person and no restricted property, **No** is correct. That is a statement about content, so
it must be true of the specific file, never set once for a batch.

## Text, which is a rights problem in disguise

Adobe refuses visible branding and logos, and **separately** refuses images containing
government agency names. Both are text, so `ocr_scan.py` is a rights tool as much as a
quality one.

### The measured wordmark band

Derived from hand measurements at 1:1 on real verdicts and holds:

| cap height | call |
|---|---|
| **above ~58 px** | **DROP.** One wordmark was dropped at 58 px; OCR independently read it at 62. |
| **15–58 px** | **FLAG.** Held at 57 and at 56 px on separate frames. |
| **below ~15 px** | ships. A sponsor wordmark at 15 px shipped and was accepted. |
| **generic regulatory wording, any size** | **ships regardless.** A prohibition notice naming no company and no agency shipped at 45 px. **A sign that names nobody is not a brand.** |

Calibration against the one hard case: an **agency acronym in concrete letters ~130 px
tall** was held, because a state agency name is refused separately from branding. **That
is the distinction: generic prohibition wording is not an agency name.**

### OCR CONFIRMS, IT NEVER CLEARS

**Measured: tesseract found 2 of roughly 12 real wordmarks on one screening pass — about
17%.** On another frame carrying **five legible corporate brands it returned zero words.**
On one batch it produced 18 detections across 7 files and **every one was facade texture or
foliage.**

Why it misses: it works at half resolution and gives up on stylised faces, condensed type,
script logotypes and widely spaced capitals — which is most commercial signage. The agency
acronym above was **unreadable to tesseract** because it is widely spaced capitals on
rubble; it was found by cropping a suspect area at 1:1.

**A clean scan is not proof there is no text.** The working order is: **contact sheets,
then the scan, then a 1:1 crop of anything that looked like text on a sheet even when the
scan reported nothing there.**

**And filter before reading.** On 240 archaeological files the scan returned a few thousand
three-letter shapes misread out of weathered stone. Filter to 4+ letters, ~36 px and
confidence 72, or the real hits drown.

**Its other value is confirmation.** A site information sign read at 50 px independently
confirmed the identification of a frame whose GPS put it at that site.

## Categories of subject that are a category, not a judgment call

- **Hot air balloons.** A commercial operator paints its name across the envelope because
  advertising is what the envelope is for. Two frames went out as a deliberate test with
  the branding stated — wordmarks and a web address far above the legibility threshold —
  and came back **one refused on IP, one on quality.** **There is no clean balloon frame.**
  When one appears, say so and route it out; do not measure the lettering again.
- **Vessel names and terminal signage.** Treated as benign once because "they are not
  trademarks" — and the frame was refused on IP. **A commercial vessel's name and an
  operator's terminal are property. "It is only a place name" is not a clearance.**
- **A cruise funnel in a livery named on the restrictions list** is restricted as a
  *design*, so removing a wordmark is not enough.
- **Private homes on the water.** A release is required, and a waterfront is houses.

## Never offer a substitute frame as cleared

Two of the least predictable IP refusals on record came from the same habit: finding a
problem in frame A and recommending frame B of the same scene **without running frame B
through the same scrutiny.** One hold note had explicitly named the refused frame as "the
clean alternative."

**Say what frame B still carries.**

## The IP calls carry real per-file variance

Three near-identical pairs split opposite ways in the same submission:

- a cathedral **facade** refused; a **carved coat of arms on that same facade** and a
  **statue in a niche on it** both accepted;
- one Art Deco tower crown refused; **another Art Deco crown, same city, same shoot, same
  composition**, accepted;
- a public fountain and its bronze sculpture refused; **a 1928 bronze equestrian statue
  accepted twice.**

The only pattern surviving all three is weak: **the whole structure as primary subject is
more exposed than a detail of it.** Say that as a tendency, never as a rule.

**So a refusal is not proof the call was wrong, and an acceptance is not proof it was
safe.** When a rights flag is raised, the useful sentence is factual: *the last four frames
carrying this flag were refused.* Nothing else in this package has predicted anything that
well.

## Where the rights research should start

**Grep a local mirror of Adobe's own contributor documentation before searching the web.**
On one occasion a single grep for the word "limit" produced Adobe's own statement that
upload limits exist, which nothing else had ever looked for — and that sentence sits in the
moderation page, not in any upload page. **Grep for the WORD, not for the page you expect
to find it in.**

Then check the one thing a list cannot tell you: **what has actually happened to this
account**, which is `outcomes.py` and nothing else.
