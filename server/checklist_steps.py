"""A checklist's steps as the web runner names them, for the marks the server reads (DASH-D1-010).

    steps(text) -> [{id, title, line, end, fp}]   every step, in file order

Mirrors web/src/checklist/parse.ts parseChecklist() and marks.ts stepFingerprints(), so a mark in
data/marks/ (keyed by the step id, carrying the fingerprint of the step it was made on) can be
matched to its step here exactly as the browser matches it (ruling R-D10). Change the three together.

- Lines are split on "\\n" only and read without a trailing "\\r". Whitespace is JavaScript's
  (reviewed.JS_WS: U+FEFF included, U+001C-001F and U+0085 not), and `.` stops at "\\r", U+2028 and
  U+2029, as in the browser.
- A step starts at a column-0 `- [ ]`/`- [x]`/`- [X]` line; its lines are found as
  server/reviewed.py step_ends() finds them. `line` is the box line's index, `end` its last
  non-blank line's.
- id: the step's own (`**A1. Title**`, `**A1.**`, `**J1a.**`, `**D1**`, `C1. Title`) read from the
  box line as stored, PRE1..PREn for an unnumbered box, `~2`, `~3` on a repeated id.
- title: the bold title of the box line as shown (HTML comments outside code fences removed), its
  trailing colon dropped; without one, the step's first paragraph when its body opens with one,
  else "".
- fp: cyrb53 (hash53) of the step's lines `line`..`end` joined by "\\n", the box line without its
  first five characters, as 14 hex digits.
"""

import re

from server.reviewed import JS_WS, _bare, _blank, _indented

# JavaScript's regex classes, spelled out: Python's str \s leaves out U+FEFF and takes U+001C-001F and
# U+0085, and its `.` under re.S takes "\r", U+2028 and U+2029, which JavaScript's `.` does not.
JS_S = "[" + "".join(f"\\u{ord(c):04x}" for c in sorted(JS_WS)) + "]"
JS_DOT = r"[^\n\r\u2028\u2029]"
STEP_RE = re.compile(rf"- \[( |x|X)\]{JS_S}*(.*)", re.S)
HEAD_RE = re.compile(rf"\*\*([A-Z]+[0-9]+[a-z]?)\.{JS_S}*({JS_DOT}*?)\*\*{JS_S}*(.*)", re.S)
BOLD_ID_RE = re.compile(r"\*\*([A-Z]+[0-9]+[a-z]?)\b", re.ASCII)
PLAIN_ID_RE = re.compile(rf"([A-Z]+[0-9]+[a-z]?)\.{JS_S}+")
PASS_FAIL_RE = re.compile(rf"(Pass|Fail):{JS_S}*{JS_DOT}*")
PRE_PREFIX = "PRE"
_JS_WS = "".join(JS_WS)
_M32 = 0xFFFFFFFF


def _trim(line: str) -> str:
    return line.strip(_JS_WS)


def step_head(text: str) -> tuple[str | None, str, str]:
    """(id or None, bold title, the rest) of a box line's text after the box (parse.ts stepHead)."""
    m = HEAD_RE.match(text)
    if m:
        title = m.group(2)
        return m.group(1), title[:-1] if title.endswith(":") else title, m.group(3)
    m = BOLD_ID_RE.match(text)
    if m:
        return m.group(1), "", text
    m = PLAIN_ID_RE.match(text)
    if m:
        return m.group(1), "", text[m.end():]
    return None, "", text


def visible_lines(lines: list[str]) -> list[str | None]:
    """Each line as shown: HTML comments removed outside code fences, None for a line that held
    nothing but (part of) a comment (parse.ts visibleLines)."""
    fence = comment = False
    out: list[str | None] = []
    for line in lines:
        if not comment and _trim(line).startswith("```"):
            fence = not fence
            out.append(line)
            continue
        if fence:
            out.append(line)
            continue
        touched, shown, rest = comment, "", line
        while rest:
            if comment:
                e = rest.find("-->")
                if e < 0:
                    break
                rest, comment = rest[e + 3:], False
            else:
                b = rest.find("<!--")
                if b < 0:
                    shown += rest
                    break
                shown += rest[:b]
                rest, comment, touched = rest[b + 4:], True, True
        if not touched:
            out.append(line)
        else:
            out.append(shown.rstrip(_JS_WS) if _trim(shown) else None)
    return out


def _special(t: str) -> bool:
    """A trimmed line that starts a block of its own in parse.ts clBlocks (it ends a paragraph)."""
    return t.startswith(("```", ">", "|", "- ")) or bool(PASS_FAIL_RE.fullmatch(t))


def _first_paragraph(body: list[str]) -> str:
    """The text of the first block of `body` when it is a paragraph, else "" (clBlocks' first block)."""
    words: list[str] = []
    for line in body:
        t = _trim(line)
        if not t:
            if words:
                break
            continue
        if _special(t):
            break
        words.append(t)
    return " ".join(words)


def hash53(s: str) -> str:
    """marks.ts hash53 (cyrb53 over UTF-16 code units), as 14 hex digits."""
    h1, h2 = 0xDEADBEEF, 0x41C6CE57
    units = s.encode("utf-16-le")
    for i in range(0, len(units), 2):
        ch = units[i] | (units[i + 1] << 8)
        h1 = ((h1 ^ ch) * 2654435761) & _M32
        h2 = ((h2 ^ ch) * 1597334677) & _M32
    h1 = ((h1 ^ (h1 >> 16)) * 2246822507) & _M32
    h1 ^= ((h2 ^ (h2 >> 13)) * 3266489909) & _M32
    h2 = ((h2 ^ (h2 >> 16)) * 2246822507) & _M32
    h2 ^= ((h1 ^ (h1 >> 13)) * 3266489909) & _M32
    return format(4294967296 * (0x1FFFFF & h2) + h1, "x").rjust(14, "0")


def steps(text: str) -> list[dict]:
    L = [_bare(line) for line in text.split("\n")]
    V = visible_lines(L)
    out: list[dict] = []
    pre = 0
    used: dict[str, int] = {}
    i, n = 0, len(L)
    while i < n:
        box = STEP_RE.match(L[i])
        if not box:
            i += 1
            continue
        start = i
        own_id = step_head(box.group(2))[0]
        if own_id is None:
            pre += 1
            own_id = f"{PRE_PREFIX}{pre}"
        used[own_id] = used.get(own_id, 0) + 1
        sid = own_id if used[own_id] == 1 else f"{own_id}~{used[own_id]}"
        shown = STEP_RE.match(V[i]) if V[i] is not None else None
        _, title, rest = step_head(shown.group(2) if shown else "")
        body = [rest] if rest else []
        i += 1
        while i < n:
            if _blank(L[i]):
                j = i
                while j < n and _blank(L[j]):
                    j += 1
                if j < n and _indented(L[j]):
                    if V[i] is not None:
                        body.append("")
                    i += 1
                    continue
                break
            if _indented(L[i]):
                if V[i] is not None:
                    body.append(re.sub(r"^ {0,6}", "", V[i]))
                i += 1
                continue
            break
        end = i - 1
        while end > start and _blank(L[end]):
            end -= 1
        if not title:
            title = _first_paragraph(body)
        lines = L[start:end + 1]
        lines[0] = lines[0][5:]
        out.append({"id": sid, "title": title, "line": start, "end": end, "fp": hash53("\n".join(lines))})
    return out
