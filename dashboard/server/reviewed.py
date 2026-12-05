"""The reviewed twin: the shape check that makes Send back safe, and the atomic write.

    marks_only(original, reviewed)   True when `reviewed` is `original` with marks only
    step_ends(lines)                 the index of each step's last line, as the web parser finds it
    write_atomic(path, text, mode, exclusive=False)
                                     temp file in the same folder, then os.replace; exclusive: os.link,
                                     so an existing file raises FileExistsError and is left alone

A reviewed text is the original with marks only (CLAUDE.md.ref, Rules of the data 2) when,
after two undo steps, it equals the original byte for byte:

1. Every inserted Seen or Evidence block is removed. A block is a blank line, `      **Seen:**`
   (`      **Evidence:**` on an unmarked step's, ruling R-D40), an opening fence of three or more
   backticks indented six spaces, lines each indented six spaces, and the same fence again. Blocks
   are looked for only directly after a step's last line, which is the only place
   web/src/checklist/export.ts inserts them.
2. A line starting `- [x]` or `- [X]` goes back to `- [ ]`, but only where the original has
   `- [ ]` at that line.

Lines are split on "\\n" only, so a "\\r" stays part of its line and a missing final newline
stays missing; inserted lines may end in "\\r" (a CRLF checklist gets CRLF Seen and Evidence lines).

step_ends() mirrors parseChecklist() in web/src/checklist/parse.ts: a step starts at a column-0
`- [ ]`/`- [x]`/`- [X]` line; the lines after it belong to it while they are indented, and a
blank run belongs to it when the next non-blank line is indented; its last line is the last
non-blank one. Whitespace is JavaScript's (`trim()`, `\\s`), so both sides see the same steps.
"""

import os
import re
import tempfile
from pathlib import Path

SEEN_LINE = "      **Seen:**"
EVIDENCE_LINE = "      **Evidence:**"
SEEN_INDENT = "      "
FENCE_RE = re.compile(r" {6}(`{3,})")
BOX_RE = re.compile(r"- \[[ xX]\]")

# What JavaScript's String.prototype.trim() and the regex class \s treat as whitespace.
JS_WS = frozenset("\t\n\v\f\r             "
                  "     　﻿")


def _blank(line: str) -> bool:
    return all(c in JS_WS for c in line)


def _indented(line: str) -> bool:
    return bool(line) and line[0] in JS_WS


def _bare(line: str) -> str:
    """The line without its "\\r" ending, as the parser reads it."""
    return line[:-1] if line.endswith("\r") else line


def step_ends(lines: list[str]) -> set[int]:
    L = [_bare(line) for line in lines]
    ends: set[int] = set()
    i, n = 0, len(L)
    while i < n:
        if not BOX_RE.match(L[i]):
            i += 1
            continue
        start = i
        i += 1
        while i < n:
            if _blank(L[i]):
                j = i
                while j < n and _blank(L[j]):
                    j += 1
                if j < n and _indented(L[j]):
                    i += 1
                    continue
                break
            if _indented(L[i]):
                i += 1
                continue
            break
        end = i - 1
        while end > start and _blank(L[end]):
            end -= 1
        ends.add(end)
    return ends


def _after_seen_block(R: list[str], r: int) -> int:
    """The index after a Seen or Evidence block starting at R[r], or r itself when none starts there."""
    if r + 2 >= len(R) or _bare(R[r]) != "" or _bare(R[r + 1]) not in (SEEN_LINE, EVIDENCE_LINE):
        return r
    fence = FENCE_RE.fullmatch(_bare(R[r + 2]))
    if not fence:
        return r
    close = SEEN_INDENT + fence.group(1)
    k = r + 3
    while k < len(R) and _bare(R[k]) != close:
        if not R[k].startswith(SEEN_INDENT):
            return r
        k += 1
    return k + 1 if k < len(R) else r


def marks_only(original: str, reviewed: str) -> bool:
    orig = original.split("\n")
    R = reviewed.split("\n")
    ends = step_ends(orig)
    r = 0
    for o, line in enumerate(orig):
        if r >= len(R):
            return False
        got = R[r]
        if got[:5] in ("- [x]", "- [X]") and line.startswith("- [ ]"):
            got = "- [ ]" + got[5:]
        if got != line:
            return False
        r += 1
        if o in ends:
            r = _after_seen_block(R, r)
    return r == len(R)


def write_atomic(path: Path, text: str, mode: int, exclusive: bool = False) -> None:
    """Write `text` as UTF-8 (no BOM is added) to a temp file beside `path`, then os.replace it
    over `path`. With `exclusive`, the temp file is hard-linked to `path` instead, which the OS
    refuses with FileExistsError when `path` exists, so of two writers racing for a new file only
    one wins and the other's text never replaces it. On any failure the temp file is removed and
    `path` is left as it was."""
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix="." + path.name + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(text.encode("utf-8"))
            f.flush()
            os.fsync(f.fileno())
        os.chmod(tmp, mode)
        if exclusive:
            os.link(tmp, path)
            os.unlink(tmp)
        else:
            os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except FileNotFoundError:
            pass
        raise
