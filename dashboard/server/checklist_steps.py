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
- title: the bold title of the box line as shown (HTML comments removed by visible_lines), its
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
FENCE_RE = re.compile(rf"{JS_S}*(```|~~~)")   # parse.ts FENCE_RE: a fence for the comment rule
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


def _kept(text: str) -> str | None:
    """The end of a line, trailing space dropped; None when nothing but a comment was on it."""
    return text.rstrip(_JS_WS) if _trim(text) else None


def code_span_at(s: str, at: int) -> tuple[int, int]:
    """(run, close) for the run of backticks starting at `at` (parse.ts codeSpanAt, CommonMark): the run's
    length, and where the next run of exactly as many backticks starts, or -1 when none follows."""
    def run_at(k: int) -> int:
        j = k
        while j < len(s) and s[j] == "`":
            j += 1
        return j - k
    run = run_at(at)
    j = at + run
    while True:
        k = s.find("`", j)
        if k < 0:
            return run, -1
        m = run_at(k)
        if m == run:
            return run, k
        j = k + m


def visible_lines(lines: list[str]) -> list[str | None]:
    """Each line as shown (parse.ts visibleLines, the one rule of the checklist runner and the Docs
    reader; server/docs.py uses this one): HTML comments removed outside ``` and ~~~ fences and
    `code` spans, None for a line that held nothing but (part of) a comment. A comment closes at the
    first `-->` on its line or a later line of its paragraph; one that starts its line (up to three
    spaces before it) closes at the first `-->` on any later line, blank lines and fences in between
    (CommonMark's HTML block). A `<!--` that is not closed so (before a blank line, a fence or the end;
    for one at a line's start, before the end) stays as text."""
    out: list[str | None] = []
    fence: str | None = None
    i = 0
    while i < len(lines):
        line = lines[i]
        if fence is not None:
            out.append(line)
            if _trim(line).startswith(fence):
                fence = None
            i += 1
            continue
        m = FENCE_RE.match(line)
        if m:
            fence = m.group(1)
            out.append(line)
            i += 1
            continue
        rest, text, touched = line, "", False
        while True:
            tick, opened = rest.find("`"), rest.find("<!--")
            if tick < 0 and opened < 0:
                text += rest
                break
            if tick >= 0 and (opened < 0 or tick < opened):
                # a code span runs to the next run of exactly as many backticks; without one the backticks are text
                run, close = code_span_at(rest, tick)
                up_to = tick + run if close < 0 else close + run
                text, rest = text + rest[:up_to], rest[up_to:]
                continue
            end = rest.find("-->", opened + 4)
            if end >= 0:
                text, rest, touched = text + rest[:opened], rest[end + 3:], True
                continue
            # at the start of its line it is an HTML block (CommonMark type 2): it runs to its --> whatever comes between
            line_start = not touched and re.fullmatch(r" {0,3}", text + rest[:opened]) is not None
            j, at = i + 1, -1
            while j < len(lines) and (line_start or (_trim(lines[j]) and not FENCE_RE.match(lines[j]))):
                at = lines[j].find("-->")
                if at >= 0:
                    break
                j += 1
            if at < 0:   # not closed in its paragraph (at the start of a line: not closed at all): shown as written
                text, rest = text + rest[:opened + 4], rest[opened + 4:]
                continue
            out.append(_kept(text + rest[:opened]))
            out.extend([None] * (j - i - 1))
            i, rest, text, touched = j, lines[j][at + 3:], "", True
        out.append(_kept(text) if touched else text)
        i += 1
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
