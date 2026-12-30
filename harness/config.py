"""External tool locations, in one place.

Every script here shells out to exiftool, and a few also need tesseract. Both are
resolved in the same order:

    1. the environment variable  EXIFTOOL  /  TESSERACT
    2. the name on PATH

So the normal case is "install them and put them on PATH, change nothing here", and
the awkward case is one environment variable.

WHY THIS FILE EXISTS, AND THE ONE TRAP IT CARRIES
-------------------------------------------------
On Windows the official exiftool download unpacks as **`exiftool(-k).exe`**, and the
`(-k)` is not decoration: it makes the binary **pause for a keypress** after printing.
A script that runs it without redirecting stdin hangs forever, with no output and no
error. Every call in this package passes `stdin=DEVNULL` for that reason - see
`run_exiftool()` in `embed_metadata.py`.

If you rename the binary to `exiftool.exe`, the pause goes away and the `stdin=DEVNULL`
becomes harmless belt-and-braces. Renaming it is the recommended install.

VERSION MATTERS MORE THAN YOU WOULD EXPECT. A 2017-era exiftool cannot read Canon CR3
at all: it parses the file as generic video tracks and returns no EXIF whatever, with
no error. If raw metadata comes back empty, check the version before anything else.
"""

import os
import shutil


def _resolve(env_name, exe_name):
    v = os.environ.get(env_name)
    if v:
        return v
    found = shutil.which(exe_name)
    return found or exe_name          # fall through to the bare name; the caller reports


EXIFTOOL = _resolve("EXIFTOOL", "exiftool")
TESSERACT = _resolve("TESSERACT", "tesseract")

# Back-compatible aliases, because several scripts were written against these names.
EXIFTOOL_DEFAULT = EXIFTOOL
TESSERACT_DEFAULT = TESSERACT


def require(path, what):
    """Fail loudly and early rather than deep inside a 40-minute run."""
    if os.path.sep in path or (os.path.altsep and os.path.altsep in path):
        if not os.path.exists(path):
            raise SystemExit(
                "%s not found at %s\nSet the %s environment variable, or put it on PATH."
                % (what, path, what.upper()))
    elif shutil.which(path) is None:
        raise SystemExit(
            "%s is not on PATH (looked for %r)\nSet the %s environment variable to its "
            "full path." % (what, path, what.upper()))
    return path
