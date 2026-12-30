# How Adobe's review actually works

Everything here was measured on one contributor account across **633 submitted files and
ten moderation rounds**, by reading the portal and the payload behind it. Adobe documents
almost none of it. Where Adobe's own words exist they are quoted and marked as such;
everything else is observation, and observation from one account.

## There are two layers, and they behave completely differently

| | the machine | a person |
|---|---|---|
| **what it does** | refuses near-duplicates, and also **accepts in bulk** | the quality, rights and compliance judgment |
| **how fast** | hours | days to weeks; Adobe's own In review tab says **up to eight weeks** |
| **scope** | roams the whole upload, including submissions no person has opened | **one submission at a time** |
| **leaves a trace?** | an actor whose address shape is a service account, or no actor at all | an actor whose address shape is a mailbox |

**The machine is not only a refuser.** On one read, twelve acceptances landed in a single
day, all from the same service account, cause `null`. On another, the last two files of a
nine-batch trip were both accepted the same way. **Adobe auto-accepts as well as
auto-refuses.**

### Therefore: an acceptance is not evidence that a person looked at the file

This matters every time verdicts are used as *judgment* rather than as *outcome*. "A
moderator accepted this, therefore the risk was acceptable" is not a claim the data
supports — the file may simply never have been seen. The outcome is still the outcome;
the inference about what a human thought is the part to drop.

It bites hardest on a deliberate test. One location's test batch came back 1 accepted of
7 — and the single acceptance carried `cause: null` and the service account, so the honest
reading was **0 of 5 among the files a person judged**, not 1 of 6.

## The cause codes, and what the contributor is shown

Adobe's internal label differs from the page text, and the internal label is the more
precise of the two. Both are in the `/history` payload.

| cause | internal label | what the page shows |
|---|---|---|
| 4 | Property issues | **INTELLECTUAL PROPERTY REFUSAL** |
| 8 | Similar auto rejected | **SIMILAR CONTENT** — automated, no human needed |
| 9 | Tech problems | **QUALITY ISSUES** |
| 10 | None conformity - Visual | **NON-COMPLIANT IMAGE** |

Status codes seen: `1` data complete → `22` waiting for moderation → `4` online or `5`
refused. `state_remind_to_complete` is the **Reminder** tab — a request for a release,
**not a refusal**.

**Cause 9 is a bucket, not a measurement.** Adobe files subject-quality judgments under
the same heading as technical ones, so a frame can come back "QUALITY ISSUES" with every
measurable number clean. That has happened repeatedly; see `evidence-standards.md`.

**Cause 10 is the one to watch.** Its page lists three possible reasons and names none of
them: another artist's name, **undeclared generative AI content**, or general
non-compliance. Two files in 633 have drawn it. **If a third appears, look hard** — one of
the three reasons is undeclared generative content, and a pattern there would matter a
great deal.

## The unit of human work is the SUBMISSION

This is the most consequential structural fact and it was measured three ways.

**1. It is not a queue worked front to back.** Sorting every decided-or-pending file by
content ID recovers the exact order Adobe received them. Marking each decided or pending
draws the answer directly: the first batch uploaded and the last were both partly done,
while **the two longest unbroken runs of "pending" in 274 files were exactly 37 and
exactly 21 — two whole submissions, entire.** The third-longest run was 6.

**2. It is not a uniform draw from one pool either.** Under uniform sampling, the chance
those two submissions would both stay untouched is of order **1e-16**.

**3. Inside a submission that HAS been opened, the order is indistinguishable from
random.** A runs test over seven worked submissions gave 78 runs against 82.0 expected,
z = −0.73, with every individual batch inside |z| < 1.4. No front-loading, no
back-loading.

**And the actors are locked to submissions.** The `/history` payload names an actor on
acceptances as well as refusals — which nobody checked for four rounds, because only
refusals had ever been queried. Fetched across 162 acceptances: two actors touched only
the first upload day's submissions, three touched only the second day's, and there was
**not one crossover in 107 human decisions.** Shuffling the actor labels 200,000 times
produced the observed separation **zero times**.

**What follows, practically:**

- **A submission that nobody has been handed is invisible for days, regardless of what is
  in it.** Two submissions sat at zero human decisions for over a week while seven others
  finished. Nothing about their contents distinguished them: same pending state, same
  content type, same auto-tagger categories.
- **A batch stalling at ~75% instead of finishing is unexplained.** A second pass, a shift
  ending, items set aside — all untested.
- **This is why a measurement batch must be split across two submissions.** See
  `reviewer-variance.md`.

## Upload caps are real, official, undisclosed and per-account

Adobe's own words, from the content-moderation documentation: *"Moderation times vary
based on the volume of content in the review queue. **Upload limits help manage this
volume** and reduce the overall time required to approve or refuse content."* Announced
20 May 2025.

**There are TWO separate caps:**

| cap | what happens |
|---|---|
| a weekly submission limit | uploads pause until the week resets |
| a maximum amount of content **pending moderation** | uploads pause until the queue drains |

**Adobe publishes neither number and both are per-account**, set by "a variety of factors
related to your account, performance and approval rates."

**Every specific figure in circulation is somebody's anecdote**, and they span two orders
of magnitude: 5 a week for a new video account, 30–40 for another, ~500 for an account
that had been sending 1,000. Tidy tiers of 25 / 500 / 3,000 on third-party blogs are
marketing, not policy. **Do not quote a number for any particular account.**

On the account measured here: **279 files were pushed in 48 hours and never paused, with
a peak of 112 pending.** So that account's weekly cap is above 279 and its pending cap
above 112, which is as much as can be stated — and it is enough, because nothing at that
cadence is near a limit.

**An upload that pauses is not a refusal and not a penalty. It resets.**

### Volume does NOT make the check harsher, and the account's own record refutes it

Acceptance rate against the size of the push that carried it:

| push | files | kept |
|---|---|---|
| first | 123 | 95% |
| second | 225 | 57% |
| **third** | **279** | **83%** |

**The biggest push produced the second-best rate and the middle push the worst.** And the
detail that kills the mechanism outright: **inside that single 279-file push, one
submission kept 16 of 16 and another kept 1 of 16.** Same upload, same 48 hours, same
account, same queue depth. **A severity dial driven by volume cannot produce a 94-point
spread inside one push.**

**So do not throttle the weekly or monthly cadence.** There is no measured benefit, and
slowing down only delays the verdicts the whole process runs on.

**But there IS a real volume effect, pointed at a different axis.** The automatic
similar-content check is genuinely volume-sensitive — **to frames of one scene, not to
files per week.** Eleven frames of one theater, seven of one wall, five of one stadium:
that is what collects. Sending 100 a week instead of 279 would not have saved one of those
files; sending three frames per scene instead of eleven would have saved most of them.

## Reading verdicts out of the portal

`harness/portal_verdicts.js` has the working procedure. Four things it took real time to
establish:

- **The Not accepted tab shows ONE file's reason at a time**, in the right-hand panel, for
  the selected tile only. The other tiles carry no text at all. Screen-scraping the grid
  yields thumbnails and no verdicts.
- **There is no listing API that returns reasons.** The reason comes from a separate
  request per file, `GET /en/content/<id>/history`.
- **The file list is in the page's redux store, not the DOM**, and the store is not on
  `window`. It is reachable through a React fiber on any tile — and the portfolio page has
  no `[role="option"]`, so start the walk from an `img` there.
- **`?page=N` works on every tab**, which is how hundreds of files are enumerated without
  touching a pager.

**Read the portfolio, not just the two Uploaded Files tabs.** An accepted file appears in
**neither** Not accepted nor In review. Reading only those two once produced a confidently
wrong write-up saying a round had gone badly when it had not.

**Close the arithmetic before writing anything.** Portfolio total, Not accepted total, and
the count that left In review must all agree, file by file. On every round where that was
done it caught something.

**Six tabs, and a file missing from the portal is only established by checking all of
them:** `/uploads` (New), `/review`, `/reminder`, `/rejected`, `/logs/failure` (Upload
issues), `/releases`, plus `/portfolio`. That is how a file that silently never uploaded
was found — twice, on two separate trips.

## One privacy rule, and it is absolute

**The history payload contains the moderator's email address.** It is another person's
personal data and it does not belong in any repository, note or message.

Compare actors by a **hash** — djb2-xor, rendered base-36, truncated — and by a **masked
shape** of the local part, with letters replaced by `a` and digits by `9`. Count distinct
values. **Never write an address down.**

**And read the shape, not just whether two values differ.** One analysis counted five
distinct actors, labeled them M1–M5 and built a headline on "zero crossover in 114
decisions" — and one of the five was a service account, identifiable by a hyphenated
three-token local part and by deciding 18 files across seven submissions and both upload
days. The conclusion survived re-scoring; the number in the headline did not.

**A masked shape narrows the field and never identifies an actor.** Two different people
on one account shared the shape `aaaaaaaa` and had different hashes — one accepted 35 of
35, the other refused 5 of 5.
