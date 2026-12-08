// The checklist parser, ported from design/ui_kits/dashboard/ReviewChecklist.jsx (parser contract
// in design/design_handoff_review_dashboard/DATA_MODEL.md). Pure data, no React: the screen renders
// what this returns (blocks.tsx), and export.ts writes the reviewed twin from it.
//
// Changes from the prototype:
// - Lines are split on "\n" only and keep a trailing "\r"; the parser reads each line without it,
//   so a CRLF file parses like an LF one while export.ts still sees the bytes as stored.
// - An unnumbered box (`- [ ] git branch --show-current prints develop.`) is a step with id
//   PRE1..PREn in file order. A box opening `**A1. Title**`, `**A1.**`, `**J1a.**`, `**D1**`,
//   `**C1 (#272).**` or a plain `C1. Title` keeps that id, also when the bold title wraps to the
//   next line. An id used twice in one file gets `~2`, `~3` on its later steps, so every step
//   has a mark of its own.
// - A table cell may hold an escaped `\|`.
// - HTML comments (`<!-- src: … -->`, on one line or several) are not rendered, by the Docs
//   reader's rule (visibleLines): outside ``` and ~~~ fences and `code` spans, and an unclosed
//   `<!--` is text. Steps, sections, ids and step ends are still read from the lines as stored,
//   so this changes what is shown, never what is exported.
// server/reviewed.py step_ends() finds the same step ends; change the two together.

export type InlineKind = "text" | "code" | "strong";
export interface InlinePart {
  kind: InlineKind;
  text: string;
}

export type TextBlockType = "p" | "li" | "quote" | "pass" | "fail";
export type Block =
  | { type: TextBlockType; text: string }
  | { type: "code"; text: string }
  | { type: "table"; rows: string[][] };

export interface ChecklistItem {
  /** `A1`-style id from the file, or PRE1..PREn for an unnumbered box. */
  id: string;
  title: string;
  blocks: Block[];
  /** Index of the box line. */
  line: number;
  /** Index of the step's last non-blank line; a Seen or Evidence block goes after it. */
  end: number;
}

export type SectionContent = { kind: "blocks"; blocks: Block[] } | { kind: "item"; item: ChecklistItem };

export interface ChecklistSection {
  title: string;
  content: SectionContent[];
}

export interface ChecklistDoc {
  title: string;
  intro: Block[];
  meta: { key: string; value: string }[];
  sections: ChecklistSection[];
  items: ChecklistItem[];
}

/** A step's box line: `- [ ]`, `- [x]` or `- [X]` at column 0. */
export const STEP_RE = /^- \[( |x|X)\]\s*([\s\S]*)$/;
const HEAD_RE = /^\*\*([A-Z]+\d+[a-z]?)\.\s*(.*?)\*\*\s*([\s\S]*)$/;
const BOLD_ID_RE = /^\*\*([A-Z]+\d+[a-z]?)\b/;
const PLAIN_ID_RE = /^([A-Z]+\d+[a-z]?)\.\s+/;
export const PRE_PREFIX = "PRE";

/** The line as the parser reads it: without a trailing "\r". */
export function bare(line: string): string {
  return line.endsWith("\r") ? line.slice(0, -1) : line;
}

/** The lines of a file, split on "\n" only (a "\r" stays on its line, a missing final newline stays missing). */
export function splitLines(raw: string): string[] {
  return raw.split("\n");
}

/** A box line's text after the box: its id (null when unnumbered), the bold title, and the rest. */
export function stepHead(text: string): { id: string | null; title: string; rest: string } {
  const hm = HEAD_RE.exec(text);
  if (hm) return { id: hm[1] as string, title: (hm[2] as string).replace(/:$/, ""), rest: hm[3] as string };
  const bm = BOLD_ID_RE.exec(text);
  if (bm) return { id: bm[1] as string, title: "", rest: text };
  const pm = PLAIN_ID_RE.exec(text);
  if (pm) return { id: pm[1] as string, title: "", rest: text.slice(pm[0].length) };
  return { id: null, title: "", rest: text };
}

/** Names the steps of one file in order: their own id, PRE1..PREn when unnumbered, `~2` on a repeat. */
export function stepNamer(): (id: string | null) => string {
  let pre = 0;
  const used = new Map<string, number>();
  return (id) => {
    const base = id ?? PRE_PREFIX + ++pre;
    const n = (used.get(base) ?? 0) + 1;
    used.set(base, n);
    return n > 1 ? `${base}~${n}` : base;
  };
}

/**
 * The code span opened by the run of backticks at `at` (CommonMark): the run's length, and where the
 * next run of exactly as many backticks starts, or -1 when none follows (the run is then text).
 * `at` is the first backtick of its run. clInline and visibleLines both read spans with it.
 */
export function codeSpanAt(s: string, at: number): { run: number; close: number } {
  const runAt = (k: number) => {
    let j = k;
    while (s[j] === "`") j++;
    return j - k;
  };
  const run = runAt(at);
  for (let j = at + run; ;) {
    const k = s.indexOf("`", j);
    if (k < 0) return { run, close: -1 };
    const m = runAt(k);
    if (m === run) return { run, close: k };
    j = k + m;
  }
}

/** **bold** in text outside code; everything else is text. */
function boldParts(s: string, out: InlinePart[]): void {
  s.split(/(\*\*[^*]+\*\*)/).forEach((q) => {
    if (q.length > 4 && q.startsWith("**") && q.endsWith("**")) out.push({ kind: "strong", text: q.slice(2, -2) });
    else if (q) out.push({ kind: "text", text: q });
  });
}

/**
 * Inline markup: code spans and **bold**; everything else is text. A span opens with a run of N
 * backticks and closes at the next run of exactly N (codeSpanAt), so ``echo '`'`` is one span; one
 * space is stripped from each end when both are there and the code is not all spaces; a run that no
 * run closes is text (DASH-D1-051).
 */
export function clInline(s: string | null | undefined): InlinePart[] {
  const out: InlinePart[] = [];
  const src = String(s || "");
  let text = "";
  let i = 0;
  while (i < src.length) {
    const tick = src.indexOf("`", i);
    if (tick < 0) {
      text += src.slice(i);
      break;
    }
    const { run, close } = codeSpanAt(src, tick);
    if (close < 0) {
      text += src.slice(i, tick + run);
      i = tick + run;
      continue;
    }
    boldParts(text + src.slice(i, tick), out);
    text = "";
    const code = src.slice(tick + run, close);
    out.push({ kind: "code", text: code.startsWith(" ") && code.endsWith(" ") && code.trim() !== "" ? code.slice(1, -1) : code });
    i = close + run;
  }
  boldParts(text, out);
  return out;
}

function tableCells(row: string): string[] {
  return row.slice(1, -1).split(/(?<!\\)\|/).map((c) => c.trim().replace(/\\\|/g, "|"));
}

/** Prose lines into blocks: paragraphs, bullets, `>` callouts, tables, fenced code, Pass:/Fail: rows. */
export function clBlocks(lines: string[]): Block[] {
  const out: Block[] = [];
  let para: { type: TextBlockType; text: string } | null = null;
  let k = 0;
  const flush = () => {
    if (para) {
      out.push(para);
      para = null;
    }
  };
  while (k < lines.length) {
    const t = (lines[k] as string).trim();
    if (!t) {
      flush();
      k++;
      continue;
    }
    if (t.startsWith("```")) {
      flush();
      const code: string[] = [];
      k++;
      while (k < lines.length && !(lines[k] as string).trim().startsWith("```")) code.push(lines[k++] as string);
      k++;
      const ind = Math.min(...code.filter((c) => c.trim()).map((c) => (/^ */.exec(c) as RegExpExecArray)[0].length));
      out.push({ type: "code", text: code.map((c) => c.slice(isFinite(ind) ? ind : 0)).join("\n") });
      continue;
    }
    if (t.startsWith(">")) {
      const q = t.replace(/^>\s?/, "");
      const cur = para as { type: TextBlockType; text: string } | null;
      if (cur && cur.type === "quote") cur.text += " " + q;
      else {
        flush();
        para = { type: "quote", text: q };
      }
      k++;
      continue;
    }
    if (t.startsWith("|")) {
      flush();
      const rows: string[][] = [];
      while (k < lines.length && (lines[k] as string).trim().startsWith("|")) {
        const r = (lines[k] as string).trim();
        if (!/^\|[\s|:-]+\|$/.test(r)) rows.push(tableCells(r));
        k++;
      }
      out.push({ type: "table", rows });
      continue;
    }
    if (/^- /.test(t)) {
      flush();
      para = { type: "li", text: t.slice(2) };
      k++;
      continue;
    }
    const pf = /^(Pass|Fail):\s*(.*)$/.exec(t);
    if (pf) {
      flush();
      para = { type: (pf[1] as string).toLowerCase() as "pass" | "fail", text: pf[2] as string };
      k++;
      continue;
    }
    const cur = para as { type: TextBlockType; text: string } | null;
    if (cur && cur.type !== "quote") cur.text += " " + t;
    else {
      flush();
      para = { type: "p", text: t };
    }
    k++;
  }
  flush();
  return out;
}

/** A line that opens or closes a code fence for the comment rule: ``` or ~~~ after any indent. */
export const FENCE_RE = /^\s*(```|~~~)/;

/** The end of a line, trailing space dropped; null when nothing but a comment was on it. */
function kept(text: string): string | null {
  return text.trim() ? text.replace(/\s+$/, "") : null;
}

/**
 * Each line as it is shown: HTML comments removed outside ``` and ~~~ fences and `code` spans, or
 * null for a line that held nothing but (part of) a comment. A comment closes at the first `-->` on
 * its line or a later line of the same paragraph; one that starts its line (up to three spaces before
 * it) closes at the first `-->` on any later line, blank lines and fences in between (CommonMark's
 * HTML block). One that does not close so is not a comment, and its `<!--` stays as text. The one rule
 * for the checklist runner and the Docs reader (docs/markdownParse.ts hideComments); server/checklist_steps.py
 * visible_lines is its port, used by server/docs.py too.
 */
export function visibleLines(lines: readonly string[]): (string | null)[] {
  const out: (string | null)[] = [];
  let fence: string | null = null;
  let i = 0;
  while (i < lines.length) {
    const line = lines[i] as string;
    if (fence !== null) {
      out.push(line);
      if (line.trim().startsWith(fence)) fence = null;
      i++;
      continue;
    }
    const f = FENCE_RE.exec(line);
    if (f) {
      fence = f[1] as string;
      out.push(line);
      i++;
      continue;
    }
    let rest = line;
    let text = "";
    let touched = false;
    for (;;) {
      const tick = rest.indexOf("`");
      const open = rest.indexOf("<!--");
      if (tick < 0 && open < 0) {
        text += rest;
        break;
      }
      if (tick >= 0 && (open < 0 || tick < open)) {
        // a code span runs to the next run of exactly as many backticks; without one the backticks are text
        const { run, close } = codeSpanAt(rest, tick);
        const upTo = close < 0 ? tick + run : close + run;
        text += rest.slice(0, upTo);
        rest = rest.slice(upTo);
        continue;
      }
      const end = rest.indexOf("-->", open + 4);
      if (end >= 0) {
        text += rest.slice(0, open);
        rest = rest.slice(end + 3);
        touched = true;
        continue;
      }
      // at the start of its line it is an HTML block (CommonMark type 2): it runs to its --> whatever comes between
      const lineStart = !touched && /^ {0,3}$/.test(text + rest.slice(0, open));
      let j = i + 1;
      let at = -1;
      while (j < lines.length && (lineStart || ((lines[j] as string).trim() !== "" && !FENCE_RE.test(lines[j] as string)))) {
        at = (lines[j] as string).indexOf("-->");
        if (at >= 0) break;
        j++;
      }
      if (at < 0) {
        // not closed in its paragraph (at the start of a line: not closed at all): shown as written
        text += rest.slice(0, open + 4);
        rest = rest.slice(open + 4);
        continue;
      }
      out.push(kept(text + rest.slice(0, open)));
      for (let k = i + 1; k < j; k++) out.push(null);
      i = j;
      rest = (lines[j] as string).slice(at + 3);
      text = "";
      touched = true;
    }
    out.push(touched ? kept(text) : text);
    i++;
  }
  return out;
}

export function parseChecklist(raw: string): ChecklistDoc {
  const L = splitLines(raw).map(bare);
  const V = visibleLines(L);
  const doc: ChecklistDoc = { title: "", intro: [], meta: [], sections: [], items: [] };
  let buf: string[] = [];
  let sec: ChecklistSection | null = null;
  let i = 0;
  const nameStep = stepNamer();
  const flushBuf = () => {
    const b = clBlocks(buf);
    buf = [];
    if (!b.length) return;
    if (sec) sec.content.push({ kind: "blocks", blocks: b });
    else doc.intro.push(...b);
  };
  while (i < L.length) {
    const l = L[i] as string;
    const v = V[i] ?? null;
    if (/^# /.test(l)) {
      doc.title = (v ?? "").slice(2).trim();
      i++;
      continue;
    }
    if (/^## /.test(l)) {
      flushBuf();
      sec = { title: (v ?? "").slice(3).trim(), content: [] };
      doc.sections.push(sec);
      i++;
      continue;
    }
    if (/^---\s*$/.test(l)) {
      flushBuf();
      i++;
      continue;
    }
    const m = !sec && /^\*\*([^*]+?):\*\*\s*(.*)$/.exec(l);
    if (m) {
      flushBuf();
      let value = (/^\*\*[^*]+?:\*\*\s*(.*)$/.exec(v ?? "")?.[1] ?? "").trim();
      i++;
      while (i < L.length && (L[i] as string).trim() && !/^(\*\*|#|- |\|)/.test((L[i] as string).trim())) {
        const shown = V[i++];
        if (shown) value += (value ? " " : "") + shown.trim();
      }
      doc.meta.push({ key: m[1] as string, value });
      continue;
    }
    const it = STEP_RE.exec(l);
    if (it) {
      flushBuf();
      const start = i;
      const id = nameStep(stepHead(it[2] as string).id);   // ids from the line as stored, like marks.ts
      const head = stepHead((v !== null ? STEP_RE.exec(v)?.[2] : undefined) ?? "");
      let title = head.title;
      const rest = head.rest;
      const body = rest ? [rest] : [];
      i++;
      while (i < L.length) {
        if (!(L[i] as string).trim()) {
          let j = i;
          while (j < L.length && !(L[j] as string).trim()) j++;
          if (j < L.length && /^\s/.test(L[j] as string)) {
            if (V[i] !== null) body.push("");
            i++;
            continue;
          }
          break;
        }
        if (/^\s/.test(L[i] as string)) {
          const shown = V[i];
          if (shown !== null && shown !== undefined) body.push(shown.replace(/^ {0,6}/, ""));
          i++;
          continue;
        }
        break;
      }
      let end = i - 1;
      while (end > start && !(L[end] as string).trim()) end--;
      const blocks = clBlocks(body);
      const first = blocks[0];
      if (!title && first && first.type === "p") {
        blocks.shift();
        title = first.text;
      }
      const item: ChecklistItem = { id, title, blocks, line: start, end };
      doc.items.push(item);
      if (!sec) {
        sec = { title: "", content: [] };
        doc.sections.push(sec);
      }
      sec.content.push({ kind: "item", item });
      continue;
    }
    if (v !== null) buf.push(v);
    i++;
  }
  flushBuf();
  return doc;
}
