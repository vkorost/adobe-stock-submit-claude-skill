# adobe-stock-submit

A Claude Code skill, and the tools it drives, for preparing travel photographs for Adobe
Stock: selecting the candidate images, writing the titles and keywords from GPS and from
what is visible in the frame, and checking a batch before it is uploaded.

Most of what it checks for has nothing to do with the photograph. A file is refused
because its color profile is wrong, because the title and keywords never reached the file
itself, or because it is the fourth frame of a scene that was allowed three. Those are
preventable and they are invisible on screen, which is the reason any of this is
automated.

---

## Thirteen years of microstock, and why I stopped

I was in microstock from about 2005 until 2018, and in all that time I never shot
specifically for "*stock*". I photographed whatever I liked for myself (travel photo
albums, printed and online) and then went through the shots and pulled out anything that
might also sell on the microstock sites.

In 2018 I quit, and the reason was arithmetic.

By the end the portfolio across all the major sites was earning a small fraction of what
it had brought in a decade earlier, and the work had not shrunk by one minute. Every
single file still needed a title and a couple of dozen keywords, typed by me, one at a
time, after the fun part was over. **The money was nowhere near justifying the hours.** So
I stopped, and I did not think about it again for years, checking the earnings once a
year, when it was time to pay taxes.

### Why I came back

Nothing about the economics. What changed is that the tedious half became ***automatable***.

Titles and keywording are the most tedious part of microstock, and they are also the most
*mechanical* part of it: a title has a byte limit, a keyword list has an order
that matters, and a place name either checks out against the coordinates or it does not.
When AI tools got good enough to be worth testing, I remembered the old hobby and wanted
to know one thing.

**Could a machine take that half, so that I only do the part I enjoy?**

That is the question this repository exists to answer. It is not a question about revenue.

So I looked at a folder of several hundred frames from one trip and started there. Not a
business. A folder, and a question.

The question turned out to have four parts, and only the first one was interesting.

1. **Which of these have a reasonable chance of being accepted?**
2. Where was each one taken, and what landmark is it near?
3. Given that, and given what is actually visible in the frame, what should the title and
   the keywords say?
4. How do I get all of that into a CSV that Adobe accepts?

Parts two through four are bookkeeping. They are also where the whole afternoon goes, and
they are the kind of bookkeeping a script keeps more consistently than I do. So I built
this.

**What I wanted at the end of it: a folder of JPEGs that already carry their own titles
and keywords, and a CSV beside them. I upload. I select all the images, click one
checkbox (to confirm that nothing requires a release) and then hit *Submit*. That is it.**
No editing metadata in the portal, no retyping, no wondering whether the keywords went
in.

That is what it does.

### Why only Adobe Stock

Before uploading anything again I wanted to know what had happened to the business I left,
and which agencies were still worth the effort. That turned into a separate piece of work:
[a history of microstock][history], built from company filings, regulator files and
contributors' own published earnings.

What it found is that the story everybody in the trade tells is wrong in an interesting
way. Rates mostly held. What collapsed was the number of sales any one photograph could
expect: one agency's library grew from 23 million images to 771 million over eleven years
while paid downloads roughly doubled, which took the average picture from about three
licenses to a fifth of one.

**That research does not say which agency to use, and it refuses to on purpose.** It is a
history and it stops at the history. The "Adobe-only" decision is mine, and it rests on my
own earnings rather than on the book: across the agencies I had been uploading to, monthly
income went from hundreds of dollars to dozens and then to single digits, and Adobe Stock
is the only exception that still makes *some* money, which is enough to feed my curiosity
about whether I could automate the submissions with AI.

Adobe is also the control case in that research, and it is the one that spoils the simpler
story: its published contributor rate did not move across the whole period the book covers,
and what a contributor earned there fell anyway. The rate was never the thing that changed.

So this repository targets one agency. Everything mechanical in it is Adobe's: the CSV
columns, the field limits, the refusal taxonomy, the cause codes. Pointing it at another
agency would mean rewriting most of `references/metadata-and-csv.md` and all of
`references/acceptance-rules.md`.

### How the titles and keywords actually get written

The frames come off the camera with nothing useful on them. So:

- **GPS first, where there is any.** Coordinates plus proximity to a known landmark
  identify the site, and that is the strongest single input I have. It is also the one that
  has caught my own mistakes: it once put a valley name five kilometers from where I was
  standing, and it caught seventeen frames whose own catalog title named the wrong site.
  Where the camera recorded nothing, coordinates can be matched in from a location
  timeline instead. My Canon bodies record no GPS at all, so that is not a fallback for
  me, it is the normal case, and it runs through a Lightroom plugin I wrote separately:
  [lightroom-geotag-timeline-plugin][geotag]. `harness/write_gps.py` is the half that
  writes the matched position into the files, and
  it carries its own set of traps. The worst one: **the camera's UTC offset has to be
  found by scoring the match against known landmarks, never by the size of the time gap**,
  because that gap is flat across every offset and will confirm a wrong one.
- **Then look at the picture.** What is actually in the frame. Stone, columns, a harbor,
  a wall of a particular masonry style. A coordinate tells you where you were. It does not
  tell you what you pointed the camera at.
- **Then my own caption, where there is no GPS.** Some of my exports dropped location
  entirely, and on those batches my own two or three words are the only source of truth
  for what a thing is. *"Assos necropolis."* That is enough. The pipeline turns it into
  stock phrasing and fits it under the byte limit; it does not invent the identification.

The division is the point. **I was there and the script was not.** Every expensive
metadata error in my record is the same error: naming something nobody verified. Three
words from me end that whole class of problem. What the script contributes is the part
that is countable: the byte limit, the keyword order, and the same phrasing conventions
across three hundred captions instead of three hundred separate decisions.

## What this does not do

The name of the repository is broader than what is in it, so here are the edges.

- **It does not do keyword research.** It will not tell you which keywords sell, which are
  oversupplied, or what buyers are searching for. It writes keywords that are *true of the
  frame* and puts the place in the first ten. That is all.
- **It does not read anybody's portfolio.** Not mine, not a competitor's, not a top
  seller's.
- **It does not touch Adobe statistics.** No downloads, no earnings, no sales trend, no
  Insights tab.
- **It does not click Submit, and it never will.** It does not automate a login, a cookie
  or a CAPTCHA. Reading my own verdicts back off a page I am already signed into is a
  different act, and that one it does.

**It was built to get my own travel photographs submitted.** Everything else listed above
is something I did not need, so I did not build it.

## What came out of it

Two travel photo collections, as examples of what the output looks like:

- [Turkey](https://stock.adobe.com/collections/FPtl1e6oAGTpGi9SsCB11yD1rDPtdL7P)
- [Sardinia](https://stock.adobe.com/collections/wLpr9jzGcXv1xksXVNEZI1q7K0YLHWZL)

Every title and every keyword on those files was written by this pipeline, from my own
short captions (mostly just the place name) and from the coordinates, and delivered as a
CSV I uploaded without editing anything in the portal.

---

## What has to be on the machine

This is the part people actually need, so it is specific.

### Claude Code

**The skill half of this needs [Claude Code](https://claude.com/claude-code).** That is
what reads `SKILL.md`, follows the order of work in it, opens the reference file that
applies to the question in front of it, and stops when the gate refuses.

The harness half does not need it. Every script under `harness/` is plain Python with its
own command line, so the measuring, the metadata embedding, the CSV and the gate all run
on their own. **What you lose without Claude Code is the judgment**: which frames carry a
rights problem, what a title should actually say, whether a flag is worth acting on. Those
are the parts no script here can do, and they are most of the work.

### Python, and five packages

Python 3.11 or newer. Built and run on 3.13.

```bash
pip install -r requirements.txt
```

`numpy` and `scipy` do the measuring. `Pillow` opens the images.
`opencv-python-headless` is used by the burst, scene and face scripts.
`scikit-learn` is used by exactly one analysis script and nothing that gates a batch.

**The OpenCV pin is load-bearing, and it is not a preference.** It is pinned to a 4.x
release because OpenCV 5 ships no Haar cascade XML, and an unpinned install turns an older
face detector into one of those silent passes. That is not hypothetical. It happened here.

### exiftool, required

Every script that reads or writes metadata shells out to it. There is no fallback, and
**PIL is not a substitute**: it will happily tell you a file is sRGB while the EXIF tag
still says Uncalibrated.

Get it from <https://exiftool.org>.

**Two things about it that cost me real time.**

On Windows the official download unpacks as `exiftool(-k).exe`, and the `(-k)` makes the
binary pause for a keypress. A script that runs it without redirecting stdin hangs
forever, with no output and no error. Everything here passes `stdin=DEVNULL` for exactly
that reason, but **renaming it to `exiftool.exe` is the better install.**

And the version matters more than you would expect. A build from 2017 **cannot read Canon
CR3 at all.** It parses the file as generic video tracks and returns no EXIF whatever,
with no error message. If raw metadata comes back empty, check the version before you
check anything else. Use 12.x or newer.

How it gets found, in order: the `EXIFTOOL` environment variable, then `exiftool` on
`PATH`.

```bash
export EXIFTOOL="/c/Tools/exiftool/exiftool.exe"      # bash
$env:EXIFTOOL = "C:\Tools\exiftool\exiftool.exe"      # PowerShell
```

### Tesseract OCR, required in practice

`ocr_scan.py` and `screen_drop.py` shell out to it, and **the gate blocks on a missing
`ocr.json`**, so if you intend to ship a batch you need it.

Windows builds: <https://github.com/UB-Mannheim/tesseract/wiki>.
Elsewhere: `apt install tesseract-ocr` or `brew install tesseract`.
Found via the `TESSERACT` environment variable, else `tesseract` on `PATH`.

**The honest hit rate is worth more here than the feature.** On one screening pass it
found 2 of roughly 12 real wordmarks, which is about one in six, and on a frame carrying
five legible corporate brands it returned nothing at all.

It is still worth running, because when it does fire it is precise and a measured reading
is better than my estimate from looking. **But a clean OCR result is not evidence of
anything.** Run it, read it, and then examine the frame regardless.

### A YuNet model file, optional

Only `people_scan.py` wants it. Download `face_detection_yunet_2023mar.onnx` from the
OpenCV Zoo (<https://github.com/opencv/opencv_zoo>) and drop it in `models/yunet/`.

I built that script, measured it, and set it aside. Frescoes, terracotta figurines and warm
sandstone reliefs all read as skin. It also found a cat. The face call is done by eye now,
on crops at full resolution, because that is the only thing that has ever worked.

**Nothing else here uses a model of any kind.** The measurements are arithmetic.

### What you do not need

No Adobe API key and no credentials of any sort. No network access. No Lightroom, which
shows up in the notes only because several documented defects originate there. No GPU.

---

## Installing the skill

Claude Code reads skills from `.claude/skills/` in a project, or `~/.claude/skills/`
globally.

```bash
cp -r skills/adobe-stock-batch  /path/to/project/.claude/skills/
cp -r skills/fix-color-space    /path/to/project/.claude/skills/
```

Then put `harness/` somewhere the project can run it and point the scripts at your
pictures.

**`fix-color-space` ships alongside because the main workflow depends on it.** A wrong
export profile is the only condition in my whole record that *guarantees* refusal, and
repairing one is not obvious: exiftool writes tags and never pixels, so re-tagging a
ProPhoto file as sRGB makes it measurably worse.

## A ten-minute start

```bash
export PYTHONPATH=harness

cp examples/items_module_template.py harness/batch01_items.py
# then edit it: the folder, the files, the titles, the keywords

python harness/qc.py --src /path/to/batch01 --out out/batch01 --jobs 2 --no-derivatives
python harness/ocr_scan.py -o out/batch01/ocr.json /path/to/batch01/*.jpg

python harness/metadata_lint.py   --items batch01_items
python harness/write_csv.py       --items batch01_items
python harness/embed_metadata.py  --items batch01_items
python harness/embed_metadata.py  --items batch01_items --clean-backups

cp examples/REVIEW_NOTES_template.md /path/to/batch01/REVIEW_NOTES.md   # then edit it

python harness/batch_preflight.py --items batch01_items
```

Run the gate from the repository root, not from inside `harness/`. It resolves the
evidence path relative to the current directory, and run from the wrong place it reports a
missing file that exists. It fails closed, which is the safe direction, but the message
will send you off to re-run a forty minute scan for nothing.

**Then upload, and count the portal against the CSV.** One number. Two files on two
separate trips silently never went up, and nothing else would have caught either one.

## Closing the loop

Verdicts are the only ground truth here, and the portal does not hand them over easily.
`harness/portal_verdicts.js` has the procedure, which is non-obvious enough that it needed
writing down. Record them in the shape of `examples/verdicts_template.json` and the
analysis scripts start working:

```bash
python harness/separation.py  --qc out/batch01/qc.json --verdicts my_verdicts.json
python harness/randomness.py  --qc out/batch*/qc.json  --verdicts my_verdicts.json \
                              --sites my_sites.json
```

`separation.py` asks whether any metric separates your refusals from your acceptances, and
it prints the band two identical groups reach by luck at your sample size. **It is allowed
to answer "nothing separates them."** On the batch where I lost most of a submission to
quality, that was the correct answer, and I nearly spent a week tightening thresholds
before I measured it.

---

## What the verdicts taught me

The numbers in the reference files come from one account: roughly 630 files across
seventeen batches, every verdict read back from the portal and recorded per file. That is
a real calibration set and it is also a small one, so the reference files say which
findings rest on a handful of files.

Three things are worth knowing before you read any of it.

**Subject and rights matter far more than image quality.** Four batches from one trip,
same camera and same thresholds, kept 21, 82, 33 and 76 percent. No threshold explains a
spread that wide. On one location I screened three dozen files and not one failed a
technical gate: every single elimination was a rights call.

**An individual verdict is not predictable.** Within one site it measures as
indistinguishable from a coin flip, and only about a sixth of the outcome is explainable
by anything measurable at all, including where it was shot. **So predict a batch, never a
file.** Forty times on one trip the near-identical twin of a refused frame was accepted.

**And then there is the reviewer.** Strip out the automatic refusals and eight of my nine
submissions from one trip pool to roughly 97 percent accepted, one rate fitting all eight.
The ninth kept 22 percent, decided almost entirely by one person. Another submission got a
different single reviewer and kept everything, 35 of 35. **Read `reviewer-variance.md`
before relying on any acceptance rate, including as an expectation for your own next
batch.**

### The reference files, in the order worth reading them

| file | what is in it |
|---|---|
| `skipped-steps.md` | The failure record. Read it before deciding any step is optional. |
| `reviewer-variance.md` | Who opens your submission can matter more than what is in it. Measured in both directions. |
| `moderation-mechanics.md` | How the review actually runs: two layers, cause codes, assignment, the undisclosed upload caps. |
| `rights-and-restrictions.md` | Releases, landmarks, murals, crowds, architecture and legible text. This is where most eliminations come from. |
| `acceptance-rules.md` | Adobe's published gates and refusal families, set against what the outcomes said. |
| `evidence-standards.md` | How not to fool yourself. Null bands, second rounds, matched pairs. |
| `selection-playbook.md` | Which files, the scene cap, duplicates, and how to work a scene that is over it. |
| `metadata-quality.md` | Title and keyword house style, and what each lint means. |
| `metadata-and-csv.md` | Field limits, the CSV, categories, embedded metadata. |
| `harness-reference.md` | Metric by metric, with every threshold's provenance. |

## Three things that will save you the most time

**Check the color space before anything else.** It is the only condition here that
guarantees refusal, it is invisible on screen, and my own export preset shipped the wrong
profile three separate times, once on every file in a batch. Verify three ways with
exiftool, never with PIL.

**Count frames per scene, not files per week.** Adobe caps variations of one photographed
scenario at three. On one trip the automatic similar-content check, which fires with no
human attached, took more than half of everything I lost, and two thirds of those files
were sitting in scenes I had shipped over the cap. Submitting less often would not have
saved a single one of them.

**Spend the effort on subject and rights.** The largest effect I have ever measured is a
roofed excavation losing 9 frames of 11 to intellectual property, because of a modern
canopy and a visitor walkway over the top of a nine thousand year old site. Visible before
upload. Invisible to every quality metric I own.

## Machine load

**Never pass `--jobs` above 2.** Eight workers over five hundred large files pinned every
core and made the machine unusable, including the session driving it. And stopping the task
does not stop the workers: the child processes outlive a killed parent, so check for
orphans afterwards.

**Narrow before you decode.** One `exiftool -json` pass over five hundred files takes about
seven seconds in a single process and gives you ISO, GPS, capture time and dimensions,
which is enough to eliminate most candidates before a single pixel is read. That is cheaper
and faster, not just politer.

## Honest limits

- **The calibration is one account.** Your reviewers, your subjects and your acceptance
  history are not mine.
- **Four checks are documented broken and still run.** `check_registry.py` records which
  ones, with the evidence, and the gate reads that file rather than a private list. A
  private suppression list is indistinguishable from a bug.
- **No threshold here predicts an individual verdict.** The reference files say so in every
  place where it would be tempting to imply otherwise.
- **The portal is read, never driven.**

## License

MIT. See `LICENSE`.

[geotag]: https://github.com/vkorost/lightroom-geotag-timeline-plugin
[history]: https://github.com/vkorost/microstock-race-to-the-bottom
