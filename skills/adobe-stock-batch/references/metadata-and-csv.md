# Metadata, categories and the upload CSV

## Field limits

| Field | Limit | Notes |
|---|---|---|
| Title | 70 characters | Plain text, **no commas**, no special characters |
| Keywords | 50 maximum | Ordered by importance; **the first 10 carry the search weight** |
| Filename | 30 characters | Including the extension |
| Releases | 30 characters | Exact release filename, JPEG only |

This package uses **49** keywords as its own ceiling, as a margin against an off-by-one in
Adobe's counting.

Source: `manage-your-portfolio/Adobe Stock CSV requirements` →
https://helpx.adobe.com/stock/contributor/manage-your-portfolio/csv-requirements-content.html

## THE REAL TITLE LIMIT IS 64 BYTES, NOT 70

Adobe's CSV accepts 70 characters. But the title is also written into
`IPTC:ObjectName`, which is a **64-byte** field, and **exiftool truncates it silently.**

So a 65-character title goes into the CSV in full and into the file cut short, and the two
disagree. **Only the embedded-versus-CSV comparison catches it.** `write_csv.py` rejects
any title over 64 bytes at build time.

**Bytes, not characters.** A non-ASCII character costs two or three, which is one of the
reasons non-ASCII in a title is a blocking lint.

## The CSV

Columns, in this order, with these exact names:

```
Filename,Title,Keywords,Category,Releases
```

`Filename`, `Title` and `Keywords` are required; `Category` and `Releases` are optional.
Keywords go in **one comma-separated field**, which means the field must be quoted.

File rules: `.csv` only, **UTF-8**, 5,000 rows maximum, 1 MB maximum. Spreadsheet formats
are rejected. Adobe's note for non-US Excel users is to save as CSV UTF-8 explicitly, or to
re-save through a plain text editor.

Apply it through **Uploaded Files → New → Upload CSV**, then **refresh the page.** Adobe's
own documentation says so explicitly, and the refresh is the most likely explanation for
metadata that looks like it did not apply.

Adobe's own checklist, worth repeating because each item is a **silent** failure:
filenames must match the uploaded assets exactly including case and extension, release
filenames must be unique, no formulas or special characters, and **a typo in a filename
simply leaves that asset unmatched with no error.**

### A CSV is not a deliverable

`write_csv.py` writes the CSV **only if every row passes**: title ≤ 64 bytes, no commas,
no two files sharing a title, ≤ 49 keywords, no duplicates within a list, and the folder
and the CSV agreeing exactly **both ways**.

**A CSV written and later found wrong is worse than one that refuses to be written.**

And the CSV alone is not enough — see "Embedded metadata" below, and
`skipped-steps.md` for the incident that established it.

## Categories

One per file. Adobe's help page lists 21 and prints no numbers against them; the
conventional numbering is the order that page lists them, which matches what contributors
have documented.

```
 1 Animals                      12 Lifestyle
 2 Buildings and architecture    13 People
 3 Business                      14 Plants and flowers
 4 Drinks                        15 Culture and religion
 5 The environment               16 Science
 6 States of mind                17 Social issues
 7 Food                          18 Sports
 8 Graphic resources             19 Technology
 9 Hobbies and leisure           20 Transport
10 Industry                      21 Travel
11 Landscape
```

Source: `content-policies-guidelines/metadata/Choose content categories in Adobe Stock` →
https://helpx.adobe.com/stock/contributor/content-policies-guidelines/metadata/choose-right-category-content.html

### There are only two ways to set it, and one of them does not work

1. **The CSV `Category` column**, as a bare number.
2. **The per-file dropdown** in Uploaded Files: click the thumbnail, edit title, category
   and keywords in the right-hand panel. **This is authoritative and overrides anything.**

Category is **not** an embedded metadata field. Unlike title and keywords it cannot ride
inside the JPEG, so if the CSV route fails there is no fallback but the dropdown.

### THE CSV CATEGORY COLUMN IS IGNORED. Measured; do not re-litigate

Adobe's auto-tagger assigns a category the moment a file lands in Uploaded Files, **before
any CSV**, and that is what you keep.

**How it was settled.** The **In review** tab shows each file's title, keywords *and*
category together. On 12 files sitting there, title and keywords matched the CSV character
for character — so the CSV unquestionably applied. **The category matched on 2 of 12.**
Decisively, **two files sent the identical number and the portal shows two different
categories.** A wrong-but-applied mapping would at least be consistent, so the column is not
being read at all.

**Practical consequences:**

- **Keep writing the column anyway.** It costs nothing, it documents the intent, and Adobe
  may start honoring it.
- **The per-file dropdown is the only route**, at roughly 10 edits per 75-file batch.
- **Nobody has measured whether category affects sales.** Do not propose an hour of
  dropdown work before that is known. **Say the number of edits and let the owner decide.**

`make_manifest.py` prints the intended category **name** beside the number in every
manifest, so a batch can be corrected by dropdown without re-deriving anything.

## Embedded metadata

`embed_metadata.py` writes, on every file:

- `XMP-dc:Title`, `XMP-dc:Description`, `XMP-dc:Subject`
- `IPTC:ObjectName`, `IPTC:Caption-Abstract`, `IPTC:Keywords`

then **reads them back and diffs against the items module.** Zero mismatches is the only
acceptable result.

**Adobe reads embedded metadata as well as the CSV, and the embedded copy is what the
contributor sees while reviewing.** A batch once reached the portal with a perfect CSV and
every file still carrying its Lightroom title and no keywords.

Color tags written on every file, for the sRGB gate:

```
exiftool -ExifIFD:ColorSpace#=1 \
         -XMP-photoshop:ICCProfileName="sRGB IEC61966-2.1" \
         -overwrite_original -q <file>
```

**The `#` suffix is mandatory.** Without it exiftool warns "Can't convert
ExifIFD:ColorSpace (not in PrintConv)", does nothing, and **exits successfully.**

See `skipped-steps.md` for the four other ways exiftool fails silently, all of which were
paid for writing this one script.

## Artist names, real people and named creative works

**The most under-appreciated metadata rule.**

Adobe's policy page lives under the **generative-AI** section of the help site, which makes
it easy to assume it only applies to AI content. **It does not.** Its own by-content-type
table says, for **photos and illustrations**, commercial use: **not acceptable**;
illustrative editorial: acceptable.

The prohibition covers titles, keywords and prompts, and lists:

- the name of an artist, including single-name artists
- real known people
- fictional characters
- **the names of creative works, including art, design and architecture**
- style references: "in the style of", "inspired by", "influenced by", "in the tradition
  of", "drawing on"

Adobe's own examples of artist names include a famous modern architect.

Source: `submit-your-content/submit-generative-ai-content/Artist name policy` →
https://helpx.adobe.com/stock/contributor/submit-your-content/submit-generative-ai-content/content-policy-artist-names-real-known-people-fictional-characters.html

And the general titles page repeats it: *"Don't refer to anything involving IP, artist
names, or real people."* →
https://helpx.adobe.com/stock/contributor/content-policies-guidelines/metadata/tips-effective-titles-keywords.html

### The tension, stated honestly

Read literally, "architecture" as a named creative work would forbid naming a cathedral in
a title, which **cannot** be the enforced reading: the Adobe Stock catalog is full of
titles naming the Eiffel Tower and the Sagrada Familia, and naming the monument is the
entire basis of discoverability for an archive like this.

The reading that fits both the text and observed practice: **the rule targets IP-protected
names** — living or in-copyright artists, their specific works, modern named architecture,
brands and characters. **Naming a public monument or an antiquity is ordinary descriptive
metadata.**

### Practical rules

- **Naming the monument or site is fine**, and necessary. Keep doing it.
- **Naming a modern artist or architect is the real exposure.** The work itself is probably
  already an IP exclusion, so this rarely bites alone — but it reaches the title and the
  keywords independently of what is in the frame.
- **Naming a historical artist of a depicted out-of-copyright work is genuinely
  uncertain.** Legacy portfolios contain exactly such titles accepted years ago under
  different rules, which **proves nothing about moderation today.** This is the cheapest
  possible experiment: submit one such file and watch.
- **Historical figures inside a monument's own name are unavoidable** and have never caused
  a problem — "Victor Emmanuel II monument", "Cathedral of Saint Nicholas". The name
  belongs to the monument, not to a person being referenced.

**When a batch contains a named-artist case, flag it rather than deciding, and say which way
the evidence points.**
