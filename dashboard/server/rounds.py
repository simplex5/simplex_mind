"""A checklist round's results, read the way the web runner reads them (DASH-D1-031).

    twin_results(text)          {step id: "pass" | "fail"} from a `_reviewed.md` twin
    marks_results(file, steps)  {step id: "pass" | "fail" | None} from a data/marks/ file, or None
                                when there is no readable marks file
    doc_title(text)             the checklist's `# Title`, as the runner shows it
    named_ids(text, refs)       the ticket ids the checklist names as its own: those of its `# Title`
                                line, then those of its "closes only on your marks" sentence
    name_parts(name)            (round prefix or None, slug, date or None) of a checklist's file name

- twin_results mirrors web/src/checklist/marks.ts marksFromReviewed(): a box with an x in it
  (`[x]`, `[X]`, `[x ]`, `[ x]`) is pass; a step with no x and a Seen block (export.ts's
  `      **Seen:**` line) is fail; any other step, one with an Evidence block (an unmarked step's
  evidence, ruling R-D40) included, is unmarked and left out. The block is read only where
  export.ts inserts it (_inserted_head), so a heading inside pasted evidence or inside the step's
  own text is never taken for one. Steps are named as parseChecklist names them (stepNamer: the id
  in the box line, PRE1..PREn when unnumbered, `~2` on a repeat). Change the two together.
- marks_results applies a mark only to the step with the mark's id whose fingerprint is the mark's
  `fp` (ruling R-D10), as the runner's applySavedMarks() does: a mark for a step that is gone or
  changed since is left out, never moved. Every step of `steps` is in the answer, None unmarked.
- name_parts mirrors web/src/checklist/ChecklistList.tsx nameParts(): `NN-YYYY-MM-DD_<slug>-manual-tests.md`;
  a name that does not fit is its own slug (the name less `.md`).
"""

import json
import re
from pathlib import Path

from server.checklist_steps import JS_S, _trim, step_head, visible_lines
from server.reviewed import EVIDENCE_LINE, FENCE_RE, SEEN_LINE, _bare, _blank, _indented

# The scaffold's sentence (simplex_mind checklist_new.py: "Ticket {ticket} closes only on your marks.")
# and the hand-written plurals ("Tickets A and B close only on your marks", "...on your mark").
CLOSES_RE = re.compile(r"\bcloses? only on your marks?\b", re.I)
TWIN_BOX_RE = re.compile(rf"- \[(?: |( ?[xX] ?))\]{JS_S}*(.*)", re.S)
NAME_RE = re.compile(r"(?:(\d+)-)?(\d{4}-\d{2}-\d{2})_(.+?)-manual-tests(?:_reviewed)?\.md")
PRE_PREFIX = "PRE"


def _namer():
    """parse.ts stepNamer(): a step's own id, PRE1..PREn when it has none, `~2`, `~3` on a repeat."""
    pre = 0
    used: dict[str, int] = {}

    def name(own: str | None) -> str:
        nonlocal pre
        if own is None:
            pre += 1
            own = f"{PRE_PREFIX}{pre}"
        used[own] = used.get(own, 0) + 1
        return own if used[own] == 1 else f"{own}~{used[own]}"
    return name


def _inserted_head(L: list[str], start: int, stop: int) -> str | None:
    """The heading line of the block export.ts inserted under the step whose lines are [start, stop), as
    marks.ts insertedBlock() finds it; None when there is none. Its closing fence is the step's last
    non-blank line, its opening fence the nearest line above that is the same fence, the heading directly
    above that, and a blank line above the heading."""
    close = stop - 1
    while close >= start and _blank(L[close]):
        close -= 1
    if close < start or not FENCE_RE.fullmatch(L[close]):
        return None
    opening = close - 1
    while opening >= start and L[opening] != L[close]:
        opening -= 1
    if opening - 2 < start or L[opening - 1] not in (SEEN_LINE, EVIDENCE_LINE) or not _blank(L[opening - 2]):
        return None
    return L[opening - 1]


def twin_results(text: str) -> dict[str, str]:
    L = [_bare(line) for line in text.split("\n")]
    name = _namer()
    out: dict[str, str] = {}
    for i, line in enumerate(L):
        box = TWIN_BOX_RE.fullmatch(line)
        if not box:
            continue
        sid = name(step_head(box.group(2))[0])
        k = i + 1
        while k < len(L) and (_blank(L[k]) or _indented(L[k])):
            k += 1
        if box.group(1) is not None:
            out[sid] = "pass"
        elif _inserted_head(L, i + 1, k) == SEEN_LINE:
            out[sid] = "fail"
    return out


def marks_results(file: Path, steps: list[dict]) -> dict[str, str | None] | None:
    try:
        stored = json.loads(file.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return None
    marks = stored.get("marks") if isinstance(stored, dict) else None
    if not isinstance(marks, dict):
        return None
    out: dict[str, str | None] = {}
    for step in steps:
        mark = marks.get(step["id"])
        state = mark.get("state") if isinstance(mark, dict) and mark.get("fp") == step["fp"] else None
        out[step["id"]] = state if state in ("pass", "fail") else None
    return out


def doc_title(text: str) -> str:
    """parse.ts parseChecklist()'s doc.title: the last column-0 `# ` line, as shown (comments removed)."""
    L = [_bare(line) for line in text.split("\n")]
    V = visible_lines(L)
    title = ""
    for line, shown in zip(L, V):
        if line.startswith("# "):
            title = _trim((shown or "")[2:])
    return title


def _closing_sentences(text: str) -> list[str]:
    """Each sentence that ends in "close(s) only on your mark(s)", as shown (comments removed): the text
    from the sentence's start (after the last ". ", a full stop at a line end, or a blank line before
    it; else the file's start) to the phrase."""
    shown = "\n".join(line for line in visible_lines([_bare(x) for x in text.split("\n")]) if line is not None)
    out = []
    for m in CLOSES_RE.finditer(shown):
        start = max(shown.rfind(". ", 0, m.start()), shown.rfind(".\n", 0, m.start()), shown.rfind("\n\n", 0, m.start()))
        out.append(shown[start + 2 if start >= 0 else 0:m.start()])
    return out


def named_ids(text: str, refs) -> list[str]:
    """The ticket ids a checklist names as its own, in order, each once; `refs` is checklist_audit.ticket_refs.

    Ruling R-D38 as widened 2026-10-17: the ids of its `# Title` line (doc_title, as the runner shows
    it) and of its "closes only on your marks" sentence (the scaffold's wording since 2026-09-27; only
    that sentence, not the rest of the intro). Never a `**Branch under test:**` line (a branch name
    carries its ticket id), a passing "(SIMP-D2-096)" mention or a step citing another ticket. The
    third source, the checklist path a ticket records, is the route's (routes/checklists.py round_ids).
    """
    out: list[str] = []
    for part in (doc_title(text), *_closing_sentences(text)):
        out += [tid for tid, _, _ in refs(part) if tid not in out]
    return out


def name_parts(name: str) -> tuple[str | None, str, str | None]:
    m = NAME_RE.fullmatch(name)
    if not m:
        return None, name[:-3] if name.endswith(".md") else name, None
    return m.group(1), m.group(3), m.group(2)
