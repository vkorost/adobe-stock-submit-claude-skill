"""TEMPLATE for a batch items module. Copy it, rename it, fill it in.

An items module is the single source of truth for one batch: which files, what each is
called, what it is keyworded with, and where the batch lives on disk. Every tool in
`harness/` is driven by `--items <module name>`, so there is no central registry to keep
in step - **which is the whole reason it works this way.** An earlier design kept batch
paths in a dict inside the gate, and a batch that was built, validated and ready was
invisible to the gate because nobody had added its row. The module declares itself.

Put your copy in `harness/` (or anywhere on PYTHONPATH) and name it for the batch:
`batch01_items.py`, `batch02_items.py`.

    python harness/metadata_lint.py    --items batch01_items
    python harness/write_csv.py        --items batch01_items
    python harness/embed_metadata.py   --items batch01_items
    python harness/batch_preflight.py  --items batch01_items

WRITE THE DOCSTRING AS IF SOMEBODY ELSE WILL READ IT, BECAUSE THEY WILL - probably you,
months later, trying to work out why a file was titled the way it was. Record, at minimum:

  * where the place names came from. GPS, a caption you wrote in the field, or a guess.
    **Which of those three it was is the single most useful line in the file.**
  * every identification you were not sure about, and what you did instead.
  * anything shipped over a flag, and whose decision that was.
  * what was deliberately left out, and why.

Those notes are not bookkeeping. On one account, five titles in a single batch named the
wrong thing - a valley 5 km from where the camera stood, a tower identified from a
silhouette the geometry ruled out, an inscription given to the wrong civilization at a
site that has two - and **every one of them passed a GPS cross-check, thirty-three contact
sheets and a review page.** The notes are what let the next person find that class of
error. See `references/metadata-quality.md`.
"""

# --------------------------------------------------------------------------- #
# Where the batch lives, and what it is called.
# --------------------------------------------------------------------------- #

# The folder holding the JPEGs that will be uploaded. Metadata is embedded in place, and
# the CSV is written beside them, so this is also the folder you upload FROM.
#
# KEEP THE r PREFIX on Windows. Without it, `\t` in a path becomes a tab, `\b` a
# backspace, and the error you get names a directory that looks nothing like what you
# typed. (Paid for while testing this very template.)
BATCH = r"C:\path\to\this\batch"

# The CSV filename, written into BATCH. Name it for the folder, not for a global counter:
# a filename stops being a unique key the moment two trees both hold "batch_01.csv".
CSV_NAME = "adobe_batch_01.csv"

# Where qc.json and ocr.json for this batch live, relative to the repo root: out/<OUT>/.
OUT = "batch01"

# The project-wide batch number, which is what you attribute VERDICTS by. Keep it here
# rather than in the CSV filename, because the filename is no longer unique once you name
# CSVs after folders. Increment it for every batch you ever send.
GLOBAL = 1

# One category per file. Adobe publishes 21 and prints no numbers; the conventional
# numbering is the order that page lists them (21 = Travel, 11 = Landscape,
# 2 = Buildings and architecture, 15 = Culture and religion).
# **The CSV Category column is ignored** - Adobe's own auto-tagger assigns one on upload
# and only the per-file dropdown in the portal overrides it. Fill this in anyway: it
# costs nothing, it documents the intent, and it may start being honoured.
CAT = 21

# --------------------------------------------------------------------------- #
# Keyword blocks.
#
# FIVE PLACE TERMS LEADING, NOT TEN. Adobe weights the first ten keywords, so the place
# must be in them - but a ten-term place block put 7 of the first 10 keywords IDENTICAL
# across every frame of one site, and identical metadata across similar frames is itself
# a similar-content trigger. Five leaves room for what makes each frame different.
#
# The TAIL holds the buyer filters that are true of the frame. `no people` on a frame with
# people in it is wrong metadata, and wrong metadata is its own refusal reason - so a
# frame with visible figures simply does not get that keyword. Re-check `horizontal` /
# `vertical` after any crop: a crop can turn a landscape into a portrait.
# --------------------------------------------------------------------------- #

PLACE = ["City", "Region", "Country", "Landmark name", "Area"]

TAIL = ["architecture", "travel", "tourism", "outdoors",
        "daytime", "no people", "horizontal"]

# --------------------------------------------------------------------------- #
# The files.
#
# Title rules that are mechanical, enforced by metadata_lint.py and the gate:
#   * 64 BYTES maximum, not 70. Adobe's CSV accepts 70, but the title is also written to
#     IPTC:ObjectName, a 64-byte field, and exiftool truncates it SILENTLY. A 65-character
#     title goes into the CSV whole and into the file cut short, and only an
#     embedded-versus-CSV diff ever catches it.
#   * no commas, anywhere.
#   * at least four words, and it must name a declared place.
#   * no two files in the batch share a title or a keyword set.
#
# Keyword rules: 15 to 49, no duplicates within a list, the place inside the first ten.
# 24 to 32 is the working band. Do NOT pad toward 49 with weak synonyms - irrelevant
# keywords are an actual refusal reason, while a count of 22 is only an advisory.
# --------------------------------------------------------------------------- #

ITEMS = [
    {
        "src": "EXAMPLE1.jpg",
        "category": CAT,
        "title": "Short clear sentence naming the subject and the place",
        "keywords": PLACE + [
            "subject noun", "material", "detail", "setting", "light",
        ] + TAIL,
    },
    {
        "src": "EXAMPLE2.jpg",
        "category": CAT,
        # Three survivors of one scene need three genuinely DIFFERENT titles describing
        # what differs between the frames. Exact-match uniqueness is not enough: two
        # titles that are the same words reordered pass it and should not.
        "title": "A different sentence about a different aspect of it",
        "keywords": PLACE + [
            "other subject noun", "other detail", "other setting",
        ] + TAIL,
    },
]

# --------------------------------------------------------------------------- #
# Optional blocks. The gate reports their absence as an ADVISORY, never a block, because
# "nothing was removed" is a legitimate state - but if you did remove or clear something,
# recording it here is how the next batch avoids re-deciding it.
# --------------------------------------------------------------------------- #

# Files pulled out of the batch, with the reason. NEVER DELETE A STAGED FILE: move it to
# a named side folder and say where it went.
REMOVED = {
    # "EXAMPLE3.jpg": "true repeat of EXAMPLE2 - 0 s apart, same focal length, same "
    #                 "framing. Moved to ../batch01-removed/.",
}

# Candidates a mechanical dupe pass nominated and you CLEARED by looking at them. Worth
# recording, because capture time plus focal length nominates a candidate and never
# identifies a duplicate: run mechanically over one batch it produced 30 candidates and
# exactly 2 were real. A portrait/landscape pair shot seconds apart is NOT a duplicate -
# it is deliberate, because buyers filter on orientation.
NOT_DUPES = {
    # "EXAMPLE1.jpg": "nominated against EXAMPLE2 on time+focal. Different wall, "
    #                 "different end of the site. Both ship.",
}

# SHIP-grade files deliberately held back, with the reason. Usually the scene cap.
HELD = {
    # "EXAMPLE4.jpg": "third frame of the same view - scene cap. Candidate for a later "
    #                 "batch once this one has verdicts.",
}

# Only needed when the batch is drawn from more than one staging folder: maps each
# filename to the folder it was copied FROM, so the originals can be traced.
SOURCES = {
    # "EXAMPLE1.jpg": r"C:\path\to\drop-01",
}
