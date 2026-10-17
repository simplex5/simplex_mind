// Console lines as a capture carries them. The page keeps its own 30 s ring (page_hook.js); what it hands
// over is checked again here, since it comes from the page: the window, the kinds and the caps (R-D37).
// Every URL inside a line is reduced like a request URL first, then the line is capped (R-D37 as
// extended: a stack frame carries the page's query string otherwise). The work is bounded first: only
// the newest LINES_MAX lines are reduced, each cut to the page's own bound RAW_MAX before it is.

import { KINDS, LINES_MAX, RAW_MAX, TEXT_MAX, WINDOW_MS } from "./limits.js";
import { stripUrlsInText } from "./strip.js";

/** `text` cut to RAW_MAX, its URLs reduced, then cut to TEXT_MAX characters. */
export function capText(text) {
  const s = stripUrlsInText((typeof text === "string" ? text : String(text)).slice(0, RAW_MAX));
  return s.length > TEXT_MAX ? s.slice(0, TEXT_MAX) : s;
}

/**
 * The page's entries `{at: ms, kind, text}` as the capture's console: those of the last WINDOW_MS before
 * `now`, oldest first, at most LINES_MAX (the newest), each `{time: ISO, kind, text}` with its URLs reduced and its text capped.
 * An entry with no readable time is dropped; an unknown kind becomes "log".
 */
export function consoleForCapture(entries, now) {
  const from = now - WINDOW_MS;
  const kept = [];
  for (const e of Array.isArray(entries) ? entries : []) {
    if (!e || typeof e !== "object") continue;
    const at = Number(e.at);
    if (!Number.isFinite(at) || at < from || at > now) continue;
    kept.push({ at, kind: KINDS.includes(e.kind) ? e.kind : "log", text: e.text ?? "" });
  }
  kept.sort((a, b) => a.at - b.at);
  return kept.slice(-LINES_MAX).map((e) => ({ time: new Date(e.at).toISOString(), kind: e.kind, text: capText(e.text) }));
}
