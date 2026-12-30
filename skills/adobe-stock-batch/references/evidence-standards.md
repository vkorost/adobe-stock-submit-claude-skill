# Evidence standards: how not to fool yourself

Every rule here was bought by getting it wrong first. They are listed in the order they
cost the most.

## 1. A finding waits for its SECOND ROUND before it becomes a threshold

A check once passed every test available:

- it sat **outside the null band** on the round it was fitted to;
- it had a **believable physical mechanism** (a long lens through haze lifts the black
  point, and the metric tracked focal length at r = +0.41);
- it **split all five matched pairs the same way**.

It went into the thresholds capped at FLAG. Eleven days and four times the data later it
measured **AUC 0.48 pooled, 0.53 within one submission, and 0.35 within another — the sign
reversed**, with the refused frames having the *deeper* blacks.

**Five matched pairs and a null band fitted to 22-against-12 can agree by luck, and here
they did.** The cost was small only because it had been capped at FLAG. The same mistake
on a FAIL would have cost files.

**The check was deleted and a long note left where its threshold had been**, so that the
next person who notices refused frames looking hazy finds the autopsy instead of
rebuilding it. **Do that.** A deleted check with no note gets reinvented.

## 2. A recorded number is a claim, not a measurement. Re-run it

The same check's original figure was written down as **"AUC 0.22"**. Re-run against the
very same verdicts file it comes out at **0.63** — inside the noise band.

Nobody re-checked it for eleven days **because it was already written down**. And the sign
did not even match the medians printed beside it on the same line.

**Re-derive a number before building on it.** A related case: a "files shipped" total sat
in a project memory for over a week and was simply wrong; the correct figure came from
re-counting the items modules minus each module's own removal list. **A number written once
and never re-derived is the most reliable source of error in this entire package.**

## 3. Run the separation test BEFORE touching any threshold

`harness/separation.py` asks whether **any** metric separates the refusals from the
acceptances, and — this is the part that matters — **prints the band two identical groups
reach by luck at the sample size actually in hand.** On 22 against 12 that band is 0.34 to
0.66, so an AUC of 0.70 looks like a finding and is not one.

**It is allowed to answer "nothing separates them", and that is a result, not a failure.**
On the submission that lost 22 files to quality, the honest answer was exactly that:
acuity 0.58, ISO 0.48, grain 0.55, focus coverage 0.51. Every one inside the band.

**A refusal the instruments cannot see is not evidence that the instruments are set
wrong.**

## 4. A matched pair beats a hundred files of group statistics

Two consecutive frames of one scene that went opposite ways hold the subject, the light,
the lens and the moment fixed. **Any difference between them is the whole explanation, or
there is no explanation.**

Three such pairs settled one round in minutes after group medians had said nothing for an
hour. In one of them the *refused* frame was the quieter of the two. In another, a frame
was refused on quality with the **lowest measured grain in the entire 240-frame trip**.

The archive contains this experiment by accident, in every burst of consecutive frames.
Use it.

## 5. Measure reproducibility before attributing anything to the files

`harness/randomness.py` is the instrument. Group decided files into scenes, take every
within-scene pair, count how often a pair disagrees, then shuffle the verdicts and count
again:

> **randomness = observed disagreement ÷ disagreement when the verdicts are shuffled**

0.0 means a scene always lands as a unit. 1.0 means knowing one frame's verdict tells you
nothing about the frame beside it.

**Measured: 1.00, dead on.** 316 within-scene pairs, 91 discordant (29%), and shuffling
within site gives exactly 91. It survives every cut: 0.90 restricted to the eight sites
large enough that "site" cannot stand in for "scene", **1.13** for pairs under 60 seconds
apart, **1.22** for pairs under 20 seconds apart. The tightest pairs disagree slightly
*more* than chance.

**Two refinements, both of which make the number smaller and therefore more
conservative:** shuffle **within site**, so a site's own rate is not credited as
scene-level prediction; and drop the IP, similar-content and non-compliant refusals,
because the near-duplicate check is *designed* to accept one frame of a scene and refuse
the rest, which manufactures systematic rather than random disagreement.

**Two innocent explanations were tested and both fail.**

- **Not informal de-duplication.** A human quietly keeping the first frame of a burst
  would produce exactly this. Burst position says otherwise: 1st 30%, 2nd 28%, 3rd+ 31%.
  Flat.
- **Not the weak pixel signal.** Across the 40 adjacent pairs that disagreed, the refused
  twin carries the signal 58% of the time on sharpness (p = 0.22), 48% on edge count, 35%
  on grain. **Every one a coin, none significant, two pointing backwards.**

**How much is explainable at all**, leave-one-out so nothing is credited for overfitting:

| model | pseudo-R² | AUC |
|---|---|---|
| which submission it was in | **0.19** | |
| which site it came from (29 groups) | 0.16 | **0.76** |
| submission *and* site | 0.15 | |
| best pixel metric | | 0.69 |

**Roughly 16–19% of the uncertainty in a quality verdict is explainable, and the other
80-odd per cent is not** — not by site, not by scene, not by any number the harness
produces. Site is nonetheless the best single predictor available, beating every pixel
metric, which is worth knowing when deciding where to spend effort.

Note that **adding site to submission makes the model worse.** With 186 files and 29 sites,
most per-site rates are overfitting.

**This does not call the reviewers wrong.** The estimator cannot separate "the reviewer
flipped a coin" from "the reviewer saw something real at 1:1 in one frame and not in its
neighbour." It bounds reproducibility; it does not judge competence.

## 6. Read only the extremes of a per-site table

A full per-site refusal table is the most persuasive-looking artifact the process
produces, and most of it is noise. Tested one site at a time against the global
quality-refusal rate, only **6 of 29** sites differ at p < 0.05, and after correcting for
29 comparisons **two** survive: one city site at 10 of 11 refused (p = 0.0002) and one
stone site at 0 of 18 (p = 0.002).

**Reading an ordering into the middle of that table is reading tea leaves.** Quote the
extremes; say the middle is noise.

A rights finding is exempt from this caution when the effect is enormous: 9 of 11 refused
on intellectual property against a 9.8% base rate is **p = 3.7e-8**, and no correction for
multiple comparisons touches it.

## 7. Build a sanity check that CAN be violated

Two automated cap-height measurers were built, run and thrown away before any number from
them was trusted.

- **The first saturated**: it returned values exactly equal to the crop-box height. It was
  measuring the box, not the letters. Caught because one box was 143 px tall and the
  answer came back 143.
- **The second read facade structure, not letters.** It reported a wordmark as **larger in
  the frame shot from further away** — physically impossible.

**The lesson is about the KIND of error that is cheap to catch. A measurement producing an
impossible ordering announces itself. One that is merely wrong does not.** The second
measurer was caught in seconds because a physical constraint existed to violate; the first
needed a hand check.

The published figures came from a **pixel ruler burned into the crop at known scale** —
slower, and verifiable by eye.

## 8. Look at the output, not at the numbers

Two of three burst detectors produced confident, plausible JSON and were wrong. Both were
caught the same way: by drawing the frames side by side and looking.

- The first grouped by capture time and focal length. On a long-lens walk that groups a
  **recompose** as a burst: the frames overlap so they group, but a few hundred pixels of
  camera movement slides a different building under the focus point, and it confidently
  reported which of two different buildings was sharper.
- The second gated on autofocus-window correlation and was far too strict. Five pairs that
  are visibly the same shot taken twice scored 0.42, 0.45, −0.15, 0.07 and 0.27 and were
  all rejected. **It reported 145 true repeats; the real number is far higher**, and that
  figure was given to the owner and was wrong.

**A proof sheet is not decoration. It is the only thing that catches a measurement that is
measuring the wrong object.**

## 9. A measurement that fails one question can be exactly right for another

Whole-frame similarity is **useless** for detecting a burst, because a pan scores 0.83.
It is the **correct** instrument for grouping scenes. One number, two questions, opposite
verdicts.

**Do not discard an instrument. Re-aim it.**

## 10. Say what a number means in the same breath as the number

"12 captions" was read as "only twelve frames are worth selling" — a fair reading of a
message that explained it eleven paragraphs later. The explanation existed and was in the
wrong place.

## 11. State what was NOT established, in its own section

Every analysis here that survived contact with more data had a section naming its own
limits. Every one that collapsed did not.

The specific habits worth copying: name the sample size beside every rate; say which
batches an average averages over when the spread is large; distinguish an **absence** from
an **observation** ("no actor recorded" may be an automated decision or a field the API
omits — it is not a finding); and when a hypothesis cannot be tested from the data in
hand, **say so rather than leaving it implied**.

## 12. A plausible mechanism is not a measured one

A theory that upload volume makes moderation harsher was reasonable, cost nothing to hold,
and would have cost real throughput to act on. **The test was three lines of arithmetic
over records that already existed.**

**Before researching a mechanism externally, ask what the existing record would look like
if the mechanism were true, and check that first.** It is faster, it is specific to the
account in question rather than to contributors in general, and it is the only evidence
available that cannot be anecdote.
