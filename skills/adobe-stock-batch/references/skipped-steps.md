# The failure record: steps that were skipped, and what each cost

**Read this before deciding a step is optional.** Every entry is a real incident. None of
them was a *wrong answer*. **Each was a step that did not happen**, which is a different and
more dangerous class of failure, because the output looks finished.

---

## The founding case: a CSV is not a deliverable

A batch was uploaded to Adobe. The portal showed a bare place name as the title on every
file, and **no keywords at all.**

**The CSV was correct.** It had been validated: every title under the byte limit, no commas,
no duplicate titles, every row matched to a file and every file to a row.

**The files had never been written to.** `IPTC:ObjectName` still held the Lightroom title.
`IPTC:Keywords` was empty on all 37. **Adobe reads the metadata embedded in the file as well
as the CSV**, and the embedded copy is what the contributor sees while reviewing.

Two instruments existed for exactly this:

- the builder has always written title and keywords into XMP and IPTC. **It was bypassed**
  in favor of a hand-rolled CSV-only path.
- `verify_batch.py` diffs embedded metadata against the CSV and accepts only zero
  mismatches. **It was never run.**

**The rule: a batch is not ready until the embedded metadata has been read back off the
files and diffed against the CSV.** Not "the CSV validates". That is what
`batch_preflight.py` refuses to let past, and what `embed_metadata.py` does in one pass.

---

## A check that cannot fire is worse than no check

**Three times.**

- **A perceptual-hash duplicate detector.** On its 256-bit hash, two frames that are
  visibly the same shot score 92; unrelated frames score 127; random is 128. The configured
  threshold was **46**. It could never fire. It silently reported "39 scenes in 39 files",
  which looks like a result.
- **A face detector.** The library stopped shipping the cascade XML its version needed, so
  it reported zero faces on every file — **which looks like good news.**
- **The gate's own high-ISO advisory.** It read `x.get("ISO")` while `-ISO` was never in the
  exiftool tag list, so it got `None` on every file. Found by a review, inside the gate
  built to prevent exactly this class of problem.

**The rule: before trusting a new check, recreate the failure it exists for and watch it
fire.** That was done for the embedded-metadata check — one file's title was reset and its
keywords stripped, and three checks caught it and refused the batch. **Any check that has
never been seen to fail is a comment.**

**And test it against deliberately broken fixtures.** Three blocking conditions were
verified that way: an oversize file, a file with the color space stripped, and a file under
the megapixel floor. All three fired independently. A fourth fixture — the "good" control —
**also failed, correctly, because it was 2.7 MP and under the floor. The control was badly
chosen, not the check.**

---

## PIL's save() drops EXIF, and that is how the fixtures broke

**`Image.crop().save()` writes out only the ICC profile.** `ExifIFD:ColorSpace`, ISO, focal
length and the capture date are all gone.

**A file with no ColorSpace tag is the one condition ever observed that *guarantees* an
Adobe refusal**, and nothing about the picture shows it. The gate caught it.

After any PIL write:

```
exiftool -TagsFromFile <original> -EXIF:all -ICC_Profile:all <output>
exiftool -ExifIFD:ColorSpace#=1 <output>
```

**And re-check the orientation keyword.** One crop turned a 38.3 MP landscape into a 26.0 MP
portrait, so `horizontal` became wrong — and buyers filter on orientation.

---

## Evidence must be fresher than the thing it describes

Four files were repaired from 52 MB to 33 MB. `qc.json` went on reporting them as size
failures for the rest of the session, because it had been written before the repair. **Every
subsequent reading of that batch was wrong in the same way.**

**But modification time is the wrong instrument.** The first staleness check used mtime and
raised a false alarm immediately: **embedding metadata rewrites a JPEG header and moves its
mtime while leaving every pixel alone**, so a correct run looked stale.

**Compare what the evidence recorded about the image** — dimensions exactly, size to within
a megabyte. A metadata write is then ignored and a resize or re-encode is caught.

### And that tolerance is a hole, with a known shape

Two files were retouched by hand — a crane cloned out of the sky, two people removed — and
came back **854 KB and 936 KB different at IDENTICAL dimensions.** Both inside the 1 MB
tolerance. **The gate would have accepted the stale record.**

**A clone-and-re-export changes pixels without changing size or shape, and nothing in the
gate can see it.** The fix is not to tighten the tolerance, which exists because metadata
writes cost kilobytes. **The fix is to re-run the evidence whenever the owner says they have
touched a file.**

---

## The re-save trap, in both directions

A retouch saved back at the editor's own quality setting put one file **11.8 MB back over
the 45,000,000-byte ceiling at unchanged dimensions** — a file that had already been fitted
once from 104.8 MP and 69 MB.

This is the same trap as "an sRGB re-export makes the file bigger", arriving from a new
direction: not a wider gamut or a higher export setting, but **an editor's default quality.**
It is invisible on screen.

**Any file the owner touches gets re-measured, for SIZE as well as pixels.** The byte check
catches this one; the staleness check does not, because the dimensions never changed.

---

## exiftool: five things that fail silently

All paid for in one afternoon, writing one script.

- **`-ColorSpace=1` does nothing.** It warns "not in PrintConv" and **exits clean.** The
  numeric-forcing suffix is required: `-ExifIFD:ColorSpace#=1`.
- **`-IPTC:Keywords=` deletes on the command line and NOT inside an argfile.** XMP was
  replaced while IPTC accumulated, so a second embed pass left **58 keywords where 29 were
  wanted.**
- **`-sep` given before `-@` is silently ignored.** The whole keyword list then stores as
  ONE string, and **IPTC truncates that string at 64 BYTES** — the same per-string limit
  that bites `ObjectName`. The symptom was "keywords 1 written" and a list ending mid-word.
  **Options must come after `-common_args` to reach `-execute` blocks.**
- **`-s -S` prints values with no tag names**, so any parser keyed on names gets `None` for
  everything. Use `-s` alone.
- **`-overwrite_original` halves the bytes written.** Without it exiftool writes the file
  *and* a backup it then deletes.

And one that is not silent but will hang a script: **on Windows the binary is
`exiftool(-k).exe` and the `(-k)` makes it pause for a keypress.** Always `stdin=DEVNULL`.

**One exiftool process, never one per file.** Startup dominates: 0.5 s per invocation
against 0.085 s per file when a single process is handed an argument list with `-@`.
**2,900 frames is four minutes one way and twenty-five the other.**

**And it must be current.** A 2017-era build **cannot read Canon CR3 at all** — it parses
the file as generic video tracks and returns no EXIF whatever, with no error.

---

## Do not move files while a scan is running

Two files were moved out of a batch folder while an OCR scan was running over it. The glob
had already expanded, so the scan hit a missing file, crashed, and **wrote no output at all
after scanning 38 of 39 frames.** Seven minutes lost and, worse, an apparently complete run
that produced nothing.

---

## A filter that silently drops rows is a filter that lies

A scene-grouping function **silently dropped files with no capture date.** 24 files went in
and 23 came out of the report, and **nothing said so.** It was found only because one file
had its EXIF stripped to 87 tags from a normal 337 — no ISO, no camera, no focal length, no
capture date.

**An ungrouped file is an UNCHECKED file, not a safe one.** The function now names undated
files explicitly and prints an EXIF-completeness section.

**Same class, same week:** a glob written as `*.jpg` would have silently skipped two `.jpeg`
files in a drop — exactly the failure the script existed to prevent. Widen to
`.jpg/.jpeg/.JPG/.JPEG` with a dedup, and **say why in a comment.**

---

## Things that look like duplicates and are not

Three frames were pulled from a batch as near-duplicates and had to be put back. Each was
the **portrait half of a pair** whose landscape half was kept — shot deliberately, seconds
apart, because buyers filter on orientation.

**Capture time plus focal length nominates a candidate. It never identifies a duplicate.**
30 candidates, 2 real. See `selection-playbook.md`.

---

## A recorded number is a claim, not a measurement

A quality metric passed every test available — outside the null band, a believable physical
mechanism, five matched pairs splitting the same way — and went into the thresholds capped
at FLAG. **Eleven days later it measured 0.48 on four times the data and reversed sign
within one submission.**

Worse: the original figure was recorded as **"AUC 0.22"** and **re-runs at 0.63**, inside
the noise band. Nobody re-checked it because it was already written down, and **the sign did
not even match the medians printed beside it.**

**Re-run a number before building on it. A finding waits for its second round.** Full
autopsy in `evidence-standards.md`.

---

## A header is a claim and it goes stale first

A project note carried the sentence "everything that has ever been submitted now has a
verdict." It was true the day it was written and **sat uncorrected through three moderation
rounds**, because **nobody re-reads the thing they are standing on.**

**Re-derive the summary line every time the underlying record changes**, and put the
arithmetic that supports it next to it so a reader can check it in one glance.

---

## When data is lost, it does not look lost

A power loss during an embed pass left 22 JPEGs **full size and containing nothing but zero
bytes.** The filesystem had committed each file's size; the data was still in the write
cache.

**In a file browser they look perfect** — right name, right size, right date. The only
visible symptom is that **no thumbnail renders.**

Saying "the files are zeroed" was read, entirely reasonably, as "zero-size files", and the
reply was *"I see no zero size files anywhere"*. **Say "full size, all zero bytes", and say
to switch the folder to a large-icon view**: intact files show a picture, dead ones show a
blank.

The detector, worth running after any crash:

```python
head = open(path, 'rb').read(4096)
dead = (not any(head)) or head[:2] != b'\xff\xd8'
```

**Nothing was permanently lost** because the originals were intact and the titles lived in
the items module — **which is the actual lesson: the items module is the backup.** The cost
was a re-export.

A related trap in diagnosing it: an operating system's "previous shutdown was unexpected"
event carries a **periodically written** last-alive stamp, so it is a **floor, not a time of
death.** A timeline built on it was half an hour wrong.

---

## The gate is sensitive to the working directory

Run from inside the harness folder, the gate reported **"missing out/<batch>/qc.json"** and
blocked, because it resolves the evidence path relative to the current directory. The same
run from the repository root passes.

**It failed closed, which is the safe direction** — but the message names a missing file that
exists, and it would send the next person to re-run a forty-minute scan. **Run the gate from
the repository root.**

---

## Machine load: at most 2 Python workers

`--jobs 8` over 500 large files pinned every core and made one machine unresponsive,
including the session driving it. **Never pass `--jobs` above 2** unless the owner has said,
for that specific run, that the machine is free.

Two further things that failed and must not be repeated:

- **`nohup … &` inside a background shell call does not work.** The wrapper reports exit 0
  immediately, nothing runs, and no output appears. Use a real background mode with a plain
  foreground command.
- **Stopping the task does not stop the workers.** `ProcessPoolExecutor` children outlived
  the parent and kept eight cores busy after the task was killed. **After any parallel run,
  check for orphans and kill them explicitly.**

**Narrow before you decode.** One `exiftool -json` pass over 522 files takes 7 seconds in a
single process and yields ISO, GPS, capture time and dimensions — enough to eliminate most
candidates before a single pixel is read. Expensive per-pixel work then runs only on what
survives. **That is cheaper and faster, not just politer.**
