// A small, safe markdown reader for the Docs reader (DASH-D1-032). The checklist runner's parser
// (checklist/parse.ts) reads the checklist contract, which has no headings, numbered lists or links,
// so docs get this one. Pure data, no React: Markdown.tsx renders what this returns, as React text,
// so raw HTML in a doc is shown as text and never parsed.
//
// HTML comments (hideComments) are not shown, except where they are text: inside a ``` or ~~~ fence
// or a `code` span they stay as written. A `<!--` that starts its line (after up to three spaces) runs
// to its `-->` whatever the blank lines, as CommonMark's HTML block does, so a commented-out block of
// paragraphs stays hidden. Any other `<!--` whose `-->` does not come before its paragraph ends (a
// blank line, a fence, the end of the doc) is shown literally, and so is one with no `-->` after it
// at all, so an unclosed one never hides the rest of the doc. server/docs.py visible_lines reads
// comments the same way for the index's title.
//
// Blocks: ATX headings (`#` to `######`), fenced code (``` or ~~~), `>` quotes, `|` tables, bullet
// lists (`-`, `*`, `+`), numbered lists (`1.` or `1)`), rules (`---`, `***`, `___`), paragraphs.
// A list item's indented lines join the item; a blank line ends a list. Nested lists are read as
// items of the one list.
// Inline: `code`, **bold**, *italic*, [text](url). A link is a link only for http, https and mailto
// (it opens in a new tab); any other target, an image included, shows its text alone.
import { bare, splitLines } from "../checklist/parse";

export type MdInline =
  | { kind: "text" | "code" | "strong" | "em"; text: string }
  | { kind: "link"; text: string; href: string };

export type MdBlock =
  | { type: "h"; level: number; text: string }
  | { type: "p"; text: string }
  | { type: "quote"; text: string }
  | { type: "ul"; items: string[] }
  | { type: "ol"; start: number; items: string[] }
  | { type: "code"; text: string }
  | { type: "table"; rows: string[][] }
  | { type: "hr" };

const HEADING_RE = /^(#{1,6})[ \t]+(.*?)[ \t]*#*[ \t]*$/;
const FENCE_RE = /^\s*(```|~~~)/;
const RULE_RE = /^\s*(?:(?:-[ \t]*){3,}|(?:\*[ \t]*){3,}|(?:_[ \t]*){3,})$/;
const UL_RE = /^\s*[-*+][ \t]+(.*)$/;
const OL_RE = /^\s*(\d{1,9})[.)][ \t]+(.*)$/;
const TABLE_SEP_RE = /^\|[\s|:-]+\|$/;

function cells(row: string): string[] {
  const inner = row.replace(/^\|/, "").replace(/\|$/, "");
  return inner.split(/(?<!\\)\|/).map((c) => c.trim().replace(/\\\|/g, "|"));
}

/** The end of a line, trailing space dropped; null when nothing but a comment was on it. */
function kept(text: string): string | null {
  return text.trim() ? text.replace(/\s+$/, "") : null;
}

/**
 * Each line as it is shown: HTML comments removed outside fences and `code` spans, or null for a
 * line that held nothing but (part of) a comment. A comment closes at the first `-->` on its line or
 * a later line of the same paragraph; one that starts its line (up to three spaces before it) closes
 * at the first `-->` on any later line, blank lines and fences in between. One that does not close
 * is not a comment, and its `<!--` stays.
 */
export function hideComments(lines: readonly string[]): (string | null)[] {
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
        // a code span runs to the next run of as many backticks; without one the backticks are text
        const run = (/^`+/.exec(rest.slice(tick)) as RegExpExecArray)[0];
        const close = rest.indexOf(run, tick + run.length);
        const upTo = close < 0 ? tick + run.length : close + run.length;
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

/** A doc's text as blocks; HTML comments are left out (hideComments). */
export function parseMarkdown(raw: string): MdBlock[] {
  const L = splitLines(raw).map(bare);
  const V = hideComments(L);
  // a line that held only a comment is gone, not blank: it does not split the paragraph around it
  const lines = V.filter((l): l is string => l !== null);
  const out: MdBlock[] = [];
  let para: string[] = [];
  let list: { type: "ul" | "ol"; start: number; items: string[] } | null = null;
  const flushPara = () => {
    if (para.length) out.push({ type: "p", text: para.join(" ") });
    para = [];
  };
  const flushList = () => {
    if (list) out.push(list.type === "ul" ? { type: "ul", items: list.items } : { type: "ol", start: list.start, items: list.items });
    list = null;
  };
  const flush = () => {
    flushPara();
    flushList();
  };
  let k = 0;
  while (k < lines.length) {
    const line = lines[k] as string;
    const t = line.trim();
    if (!t) {
      flush();
      k++;
      continue;
    }
    const fence = FENCE_RE.exec(line);
    if (fence) {
      flush();
      const marker = fence[1] as string;
      const code: string[] = [];
      k++;
      while (k < lines.length && !(lines[k] as string).trim().startsWith(marker)) code.push(lines[k++] as string);
      k++;
      out.push({ type: "code", text: code.join("\n") });
      continue;
    }
    const h = HEADING_RE.exec(t);
    if (h && !/^\s{4,}/.test(line)) {
      flush();
      out.push({ type: "h", level: (h[1] as string).length, text: h[2] as string });
      k++;
      continue;
    }
    if (RULE_RE.test(t)) {
      flush();
      out.push({ type: "hr" });
      k++;
      continue;
    }
    if (t.startsWith(">")) {
      flush();
      const quote: string[] = [];
      while (k < lines.length && (lines[k] as string).trim().startsWith(">")) quote.push((lines[k++] as string).trim().replace(/^>\s?/, ""));
      out.push({ type: "quote", text: quote.join(" ").trim() });
      continue;
    }
    if (t.startsWith("|")) {
      flush();
      const rows: string[][] = [];
      while (k < lines.length && (lines[k] as string).trim().startsWith("|")) {
        const r = (lines[k++] as string).trim();
        if (!TABLE_SEP_RE.test(r)) rows.push(cells(r));
      }
      out.push({ type: "table", rows });
      continue;
    }
    const ul = UL_RE.exec(line);
    const ol = ul ? null : OL_RE.exec(line);
    if (ul || ol) {
      flushPara();
      const type = ul ? "ul" : "ol";
      const cur = list as { type: "ul" | "ol"; start: number; items: string[] } | null;
      if (!cur || cur.type !== type) {
        flushList();
        list = { type, start: ol ? Number(ol[1]) : 1, items: [] };
      }
      (list as unknown as { items: string[] }).items.push(((ul ? ul[1] : (ol as RegExpExecArray)[2]) as string).trim());
      k++;
      continue;
    }
    const open = list as { items: string[] } | null;
    if (open && /^\s/.test(line) && open.items.length) {
      open.items[open.items.length - 1] += " " + t;
      k++;
      continue;
    }
    flushList();
    para.push(t);
    k++;
  }
  flush();
  return out;
}

const SAFE_HREF_RE = /^(?:https?:\/\/|mailto:)/i;
// a link or image, **bold**, *italic*
const SPAN_RE = /(!?)\[([^\]]*)\]\(\s*<?([^)\s>]*)>?(?:\s+"[^"]*")?\s*\)|\*\*([^*]+?)\*\*|(?<![*\w])\*([^*\s](?:[^*]*?[^*\s])?)\*(?![*\w])/g;

/** Inline markup of one line or paragraph; everything else is text. */
export function parseInline(s: string): MdInline[] {
  const out: MdInline[] = [];
  const push = (part: MdInline) => {
    const last = out[out.length - 1];
    if (part.kind === "text" && last && last.kind === "text") last.text += part.text;
    else if (part.kind !== "text" || part.text) out.push(part);
  };
  String(s).split(/(`[^`]+`)/).forEach((piece) => {
    if (piece.length > 1 && piece.startsWith("`") && piece.endsWith("`")) {
      push({ kind: "code", text: piece.slice(1, -1) });
      return;
    }
    let at = 0;
    for (const m of piece.matchAll(SPAN_RE)) {
      push({ kind: "text", text: piece.slice(at, m.index) });
      at = (m.index ?? 0) + m[0].length;
      if (m[2] !== undefined) {
        const text = m[2] || (m[3] ?? "");
        const href = m[3] ?? "";
        if (!m[1] && SAFE_HREF_RE.test(href)) push({ kind: "link", text, href });
        else push({ kind: "text", text });
      } else if (m[4] !== undefined) push({ kind: "strong", text: m[4] });
      else push({ kind: "em", text: m[5] as string });
    }
    push({ kind: "text", text: piece.slice(at) });
  });
  return out;
}
