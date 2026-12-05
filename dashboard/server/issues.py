"""An issue's write-up as its bug ticket's description (ruling R-D18, memory #388), and the prompt
templates (DASH-D1-009).

    format_writeup(w, capture_path=None) -> str   the description text for a write-up
    parse_writeup(text) -> w                      the write-up a description holds
    writeup_error(w) -> str | None                why `w` is not a valid write-up, or None
    pins_fingerprint(pins) -> str                 what a pinned image was drawn for (X-Pinned-For)
    load_templates(data_dir) -> [PromptTemplate]  data/templates.json, or the four defaults

A write-up is w = {area, expected, actual, repro: [str], capture: str | None, pins: [{x, y, note}],
docs: [str]}, written in the hand-off's packet shape, sections in this order and each left out when
it has nothing in it:

    Area: Pass panel

    Expected
    Countdown stays on the same row as the pass name at every width from 1024px up.

    Actual
    At 1280px the header takes the full row ...

    Repro steps
    1. Open the pass panel
    2. Resize to 1280px

    Screenshot: /abs/path/to/data/captures/c1a2b3c4d5e6.png
      [1] at 74%, 16% - Countdown clipped by panel edge
      [2] at 28.5%, 16% - Header spans the full row

    Context
      docs/specs/pass-panel.md

- The Screenshot line names the stored capture's path (the caller passes it; without one the bare
  capture id is written); the parser takes the capture id back from the file stem (`c` + 12 hex).
- A pin line is `[n] at x%, y% - note`, with a plain hyphen (the user bans em dashes in written
  output); the parser also takes an en or em dash. A pin with no note has no ` - ` part.
- Expected and Actual are free text, blank lines inside allowed. A line of theirs that would read as
  a header (`Expected`, `Actual`, `Repro steps`, `Context`, or starting `Screenshot:`) or that
  starts with a backslash is written with one backslash in front; the parser takes it off again
  (only there: a hand-written `\\foo` keeps its backslash).
- A valid w (writeup_error() is None, so that parse_writeup(format_writeup(w)) == w):
  area one line without surrounding whitespace; expected and actual without surrounding whitespace
  and without a carriage return; repro steps, docs and pin notes one line each without surrounding
  whitespace, steps and docs not empty; capture None or a capture id; pins only with a capture,
  x and y numbers from 0 to 100 with at most one decimal (a whole number comes back an int).
- A description that is not in this shape (a ticket written by the CLI) parses to an empty
  write-up with the whole text, trimmed, in Actual, so nothing is lost; a later save writes the
  shape with that text in Actual.

Templates: data/templates.json is a JSON list of {id, name, intro, outro}, every value text, id and
name not empty, ids unique. The file is edited by hand: there is no route that writes it. When it is
missing the four defaults below (the hand-off's featureData.js wording) are answered and no file
is written; a file that is not such a list raises BadTemplates naming the file.
"""

import hashlib
import json
import math
import re
from pathlib import Path

from server.captures import ID_RE

TEMPLATES_FILE = "templates.json"

FIELDS = ("area", "expected", "actual", "repro", "capture", "pins", "docs")
TEXT_HEADERS = ("Expected", "Actual")
LIST_HEADERS = ("Repro steps", "Context")
_ESCAPE_PREFIXES = ("Screenshot:", "\\")
_HEADER_RE = re.compile(r"(Expected|Actual|Repro steps|Context|Screenshot: (.+))")
_STEP_RE = re.compile(r"(\d+)\. (.+)")
_NUM = r"(\d{1,3}(?:\.\d)?)"
_PIN_RE = re.compile(rf"  \[(\d+)\] at {_NUM}%, {_NUM}%(?: [-–—] (.*))?")
_ORDER = ("Area", "Expected", "Actual", "Repro steps", "Screenshot", "Context")

DEFAULT_TEMPLATES = [
    {"id": "fix", "name": "Fix this issue",
     "intro": "Fix the issue below. Keep the change as small as possible, run the tests that cover it, "
              "and tell me which files you changed.",
     "outro": "When done, mark the issue fixed and write a one-line memory note if you learned something "
              "about this repo."},
    {"id": "investigate", "name": "Investigate only",
     "intro": "Investigate the issue below. Do not change any files. Report the root cause, the files "
              "involved, and a proposed fix.",
     "outro": "Stop after the report."},
    {"id": "checklist", "name": "Write a re-test checklist",
     "intro": "Write a manual test checklist for the fix to the issue below, in the usual "
              "NN-YYYY-MM-DD_<slug>-manual-tests.md format.",
     "outro": "Steps must be runnable in under 5 minutes. Each step needs Pass and Fail lines."},
    {"id": "explain", "name": "Explain the diff",
     "intro": "Explain what the last change for this issue did and why, in plain terms, for a reviewer "
              "who has not read the code.",
     "outro": ""},
]


def empty_writeup() -> dict:
    return {"area": "", "expected": "", "actual": "", "repro": [], "capture": None, "pins": [], "docs": []}


# -- validity

def _one_line(value) -> bool:
    return isinstance(value, str) and "\n" not in value and "\r" not in value and value == value.strip()


def _coordinate(value) -> bool:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    return math.isfinite(value) and 0 <= value <= 100 and round(value, 1) == value


def writeup_error(w) -> str | None:
    """Why `w` is not a valid write-up (one sentence naming the field), or None."""
    if not isinstance(w, dict) or set(w) != set(FIELDS):
        return f"a write-up has exactly the fields {', '.join(FIELDS)}"
    if not _one_line(w["area"]):
        return "area must be one line of text"
    for key in ("expected", "actual"):
        if not isinstance(w[key], str) or "\r" in w[key] or w[key] != w[key].strip():
            return f"{key} must be text without surrounding whitespace"
    for key, what in (("repro", "repro step"), ("docs", "doc path")):
        if not isinstance(w[key], list) or not all(_one_line(s) and s for s in w[key]):
            return f"{key} must be a list, each {what} one line of text, not empty"
    capture = w["capture"]
    if capture is not None and not (isinstance(capture, str) and ID_RE.fullmatch(capture)):
        return "capture must be a capture id (c + 12 hex) or null"
    if not isinstance(w["pins"], list):
        return "pins must be a list"
    for i, pin in enumerate(w["pins"], 1):
        if not isinstance(pin, dict) or set(pin) != {"x", "y", "note"}:
            return f"pin {i} must be {{x, y, note}}"
        if not (_coordinate(pin["x"]) and _coordinate(pin["y"])):
            return f"pin {i}: x and y are percentages from 0 to 100 with at most one decimal"
        if not _one_line(pin["note"]):
            return f"pin {i}: the note must be one line of text"
    if w["pins"] and capture is None:
        return "pins need a screenshot: set capture, or send pins []"
    return None


def pins_fingerprint(pins: list) -> str:
    """16 hex digits of the SHA-256 of `pins` as the description stores them (parse_writeup's
    output: [{x, y, note}], a whole coordinate an int), as compact JSON with sorted keys. The Issue
    carries it; the browser sends it back with a pinned image it drew, so a PUT drawn for pins that
    have changed since can be told apart (routes/issues.py put_pinned_image)."""
    text = json.dumps(pins, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


# -- format

def _num(value: float) -> str:
    return str(int(value)) if float(value).is_integer() else f"{value:.1f}"


def _needs_escape(line: str) -> bool:
    return line in (*TEXT_HEADERS, *LIST_HEADERS) or line.startswith(_ESCAPE_PREFIXES)


def _escaped(line: str) -> str:
    return "\\" + line if _needs_escape(line) else line


def _unescaped(line: str) -> str:
    return line[1:] if line.startswith("\\") and _needs_escape(line[1:]) else line


def format_writeup(w: dict, capture_path: str | None = None) -> str:
    """The description text for a valid write-up `w`; capture_path is the capture's stored path."""
    sections = []
    if w["area"]:
        sections.append(f"Area: {w['area']}")
    for header, key in (("Expected", "expected"), ("Actual", "actual")):
        if w[key]:
            sections.append("\n".join([header, *(_escaped(line) for line in w[key].split("\n"))]))
    if w["repro"]:
        sections.append("\n".join(["Repro steps", *(f"{i}. {s}" for i, s in enumerate(w["repro"], 1))]))
    if w["capture"]:
        lines = [f"Screenshot: {capture_path or w['capture']}"]
        for i, pin in enumerate(w["pins"], 1):
            note = f" - {pin['note']}" if pin["note"] else ""
            lines.append(f"  [{i}] at {_num(pin['x'])}%, {_num(pin['y'])}%{note}")
        sections.append("\n".join(lines))
    if w["docs"]:
        sections.append("\n".join(["Context", *(f"  {d}" for d in w["docs"])]))
    return "\n\n".join(sections)


# -- parse

class NotTheShape(ValueError):
    pass


def _coord(raw: str) -> int | float:
    value = float(raw)
    if not 0 <= value <= 100:
        raise NotTheShape(f"a pin coordinate of {raw}%")
    return int(value) if value.is_integer() else value


def _capture_id(path: str) -> str:
    stem = re.split(r"[/\\]", path)[-1].rsplit(".", 1)[0]
    if not ID_RE.fullmatch(stem):
        raise NotTheShape(f"the screenshot {path} is not a stored capture")
    return stem


def _sections(lines: list[str]) -> list[tuple[str, str, list[str]]]:
    """[(name, header line, body lines)] split on header lines; each section but the last ends in
    exactly one blank line, which is dropped."""
    out: list[tuple[str, str, list[str]]] = []
    for line in lines:
        m = _HEADER_RE.fullmatch(line)
        if m:
            out.append(("Screenshot" if m.group(2) is not None else line, line, []))
        elif line.startswith("Area: ") and not out:
            out.append(("Area", line, []))
        elif not out:
            raise NotTheShape("text before the first section")
        else:
            out[-1][2].append(line)
    for name, _, body in out[:-1]:
        if not body or body[-1] != "":
            raise NotTheShape(f"{name} is not followed by a blank line")
        body.pop()
    return out


def _parse(text: str) -> dict:
    w = empty_writeup()
    if not text:
        return w
    sections = _sections(text.split("\n"))
    names = [name for name, _, _ in sections]
    if names != sorted(set(names), key=_ORDER.index):
        raise NotTheShape("sections repeated or out of order")
    for name, header, body in sections:
        if name == "Area":
            w["area"] = header[len("Area: "):]
            if body or not _one_line(w["area"]):
                raise NotTheShape("Area is not one line")
        elif name in TEXT_HEADERS:
            value = "\n".join(_unescaped(line) for line in body)
            if not value or value != value.strip():
                raise NotTheShape(f"{name} empty or with surrounding blank lines")
            w[name.lower()] = value
        elif name == "Repro steps":
            if not body:
                raise NotTheShape("Repro steps with no step")
            for i, line in enumerate(body, 1):
                m = _STEP_RE.fullmatch(line)
                if not m or int(m.group(1)) != i or m.group(2) != m.group(2).strip():
                    raise NotTheShape(f"repro step {i}: {line!r}")
                w["repro"].append(m.group(2))
        elif name == "Screenshot":
            w["capture"] = _capture_id(header[len("Screenshot: "):])
            for i, line in enumerate(body, 1):
                m = _PIN_RE.fullmatch(line)
                note = (m.group(4) or "") if m else ""
                if not m or int(m.group(1)) != i or note != note.strip():
                    raise NotTheShape(f"pin {i}: {line!r}")
                w["pins"].append({"x": _coord(m.group(2)), "y": _coord(m.group(3)), "note": note})
        else:   # Context
            if not body:
                raise NotTheShape("Context with no path")
            for line in body:
                if not line.startswith("  ") or not line[2:] or line[2:] != line[2:].strip():
                    raise NotTheShape(f"context line {line!r}")
                w["docs"].append(line[2:])
    if not any(w[k] for k in FIELDS):
        raise NotTheShape("no section has anything in it")
    return w


def parse_writeup(text: str | None) -> dict:
    """The write-up in a description; text not in the shape comes back whole (trimmed) in Actual."""
    clean = (text or "").replace("\r\n", "\n").replace("\r", "\n").strip()
    try:
        return _parse(clean)
    except NotTheShape:
        return {**empty_writeup(), "actual": clean}


# -- templates

class BadTemplates(ValueError):
    pass


def load_templates(data_dir: Path) -> list[dict]:
    """data/templates.json as [{id, name, intro, outro}], or DEFAULT_TEMPLATES when it is missing."""
    path = data_dir / TEMPLATES_FILE
    if not path.exists():
        return [dict(t) for t in DEFAULT_TEMPLATES]
    try:
        got = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise BadTemplates(f"{path} is not readable JSON: {exc}") from None
    keys = ("id", "name", "intro", "outro")
    if not isinstance(got, list) or not all(
            isinstance(t, dict) and all(isinstance(t.get(k), str) for k in keys) and t["id"] and t["name"]
            for t in got):
        raise BadTemplates(f"{path} must be a JSON list of {{id, name, intro, outro}}, every value text, "
                           f"id and name not empty")
    ids = [t["id"] for t in got]
    if len(set(ids)) != len(ids):
        raise BadTemplates(f"{path} names a template id twice")
    return [{k: t[k] for k in keys} for t in got]
