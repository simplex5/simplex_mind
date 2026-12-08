// Page world (registered with world MAIN for an opted-in origin): keeps the page's console of the last
// 30 s. It wraps console.error/warn/log/info (the page's own call still runs) and listens for uncaught
// errors and unhandled rejections. It answers a dump request from relay.js, by window.postMessage with
// the source tag, with its ring. The ring is bounded here (200 lines of at most 8,000 characters) only to
// stay small: the service worker reduces the URLs in each line first and then caps it at 2,000 characters
// (R-D37), so a line is never cut before its URLs are reduced.
// A classic script, not a module: the numbers repeat lib/limits.js.

(() => {
  const TAG = "simplex_mind-console-capture";
  const WINDOW_MS = 30000;
  const RAW_MAX = 8000;   // the page's memory bound per line, 4 x the 2,000 the worker sends
  const LINES_MAX = 200;
  const mark = Symbol.for(TAG);
  if (window[mark]) return;   // injected again (opt-in on an open tab, then a second opt-in)
  window[mark] = true;

  const ring = [];

  function prune(now) {
    while (ring.length && ring[0].at < now - WINDOW_MS) ring.shift();
    while (ring.length > LINES_MAX) ring.shift();
  }

  // URLs inside a logged object's strings and keys are reduced here, one string at a time, before the
  // string becomes JSON text (fix round 2): the same rule as lib/strip.js reduceTextUrl, whose code this
  // repeats (test/page.test.js checks they agree). A plain console string is left to the worker's pass.
  const IN_TEXT = /\b(?:https?|wss?|file|chrome-extension):\/\/\S*|(?<![^\s(\[{"'`=,:@<])\.{0,2}\/\S*/gi;
  const LINE_COL = /(?::\d+){1,2}\)?$/;
  const LINE_COL_LOOK = 32;

  function reduceTextUrl(token) {
    let url = token;
    let after = 0;
    const start = token.indexOf("//");
    if (start === 0 || (start > 0 && token[start - 1] === ":")) {   // it has an authority
      const head = start + 2;
      const rest = token.slice(head);
      let end = rest.length;
      for (const c of ["/", "?", "#"]) {
        const k = rest.indexOf(c);
        if (k >= 0 && k < end) end = k;
      }
      const at = end > 0 ? rest.lastIndexOf("@", end - 1) : -1;
      url = token.slice(0, head) + rest.slice(at + 1);
      after = head + end - (at + 1);
    }
    const q = url.indexOf("?", after);
    const h = url.indexOf("#", after);
    const cut = q < 0 ? h : h < 0 ? q : Math.min(q, h);
    if (cut < 0) return url;
    const keep = url.slice(cut).slice(-LINE_COL_LOOK).match(LINE_COL);
    return url.slice(0, cut) + (keep ? keep[0] : "");
  }

  function quoted(str) {
    return JSON.stringify(str.replace(IN_TEXT, reduceTextUrl));
  }

  // A logged value as text, with bounded work (fix round 1, finding 4): at most DEPTH_MAX levels and
  // KEYS_MAX keys or items per level, and nothing more once the line has RAW_MAX characters. Parts are
  // joined with ", " and ": " so that each nested value ends at white space and the worker's URL pass
  // over the whole line stops there. It does not call toJSON, and it reads own properties through their
  // descriptors, so an accessor's getter is not called (it shows as [getter]). Not everything is avoided:
  // Object.prototype.toString reads Symbol.toStringTag (a class may define it as a getter), and a Proxy's
  // traps run; anything that throws is caught and the page's own console call still runs.
  const DEPTH_MAX = 4;
  const KEYS_MAX = 50;

  function tagOf(v) {
    return Object.prototype.toString.call(v);
  }

  function text(v, depth, budget, seen) {
    if (budget.left <= 0) return "";
    let out;
    if (typeof v === "string") {
      out = depth === 0 ? v.slice(0, budget.left) : quoted(v.slice(0, budget.left));
    } else if (typeof v === "function") {
      out = "[function " + (v.name || "anonymous") + "]";
    } else if (v === null || typeof v !== "object") {
      out = String(v);
    } else if (v instanceof Error) {
      const s = String(v.stack || v.name + ": " + v.message).slice(0, budget.left);
      out = depth === 0 ? s : quoted(s);
    } else if (seen.has(v)) {
      out = "[circular]";
    } else if (depth >= DEPTH_MAX) {
      out = Array.isArray(v) ? "[array]" : tagOf(v);
    } else if (Array.isArray(v) || tagOf(v) === "[object Object]") {
      seen.add(v);
      const isArray = Array.isArray(v);
      // An array is walked by index (O(KEYS_MAX)); a plain object by for-in, which V8 starts by listing
      // every key, so an object with a very large number of keys still costs that one listing.
      const parts = [];
      let count = 0;
      const visit = (k) => {
        if (count++ >= KEYS_MAX || budget.left <= 0) {
          parts.push("...");
          return false;
        }
        const d = Object.getOwnPropertyDescriptor(v, k);
        const key = isArray ? "" : quoted(k.slice(0, budget.left)) + ": ";
        budget.left -= key.length + 2;   // the key and the ", "; a value counts itself
        const value = d && (d.get || d.set) ? "[getter]" : text(d ? d.value : undefined, depth + 1, budget, seen);
        parts.push(key + value);
        return true;
      };
      if (isArray) {
        for (let i = 0; i < v.length; i++) if (!visit(String(i))) break;
      } else {
        for (const k in v) if (Object.prototype.hasOwnProperty.call(v, k) && !visit(k)) break;
      }
      seen.delete(v);
      budget.left -= 2;
      return isArray ? "[" + parts.join(", ") + "]" : "{" + parts.join(", ") + "}";   // its parts counted themselves
    } else if (v instanceof Date) {
      out = Number.isNaN(v.getTime()) ? "Invalid Date" : v.toISOString();
    } else {
      out = tagOf(v);   // Map, Set, a DOM node, a typed array: named, not walked
    }
    budget.left -= out.length;
    return out;
  }

  function one(arg, budget) {
    return text(arg, 0, budget, new Set());
  }

  function record(kind, args) {
    try {
      const now = Date.now();
      const budget = { left: RAW_MAX };
      let line = "";
      for (const a of args) {
        line += (line ? " " : "") + one(a, budget);
        if (budget.left <= 0) break;
      }
      ring.push({ at: now, kind, text: line.slice(0, RAW_MAX) });
      prune(now);
    } catch {
      // a console hook never breaks the page
    }
  }

  for (const kind of ["error", "warn", "log", "info"]) {
    const original = console[kind];
    if (typeof original !== "function") continue;
    console[kind] = function (...args) {
      record(kind, args);
      return original.apply(this, args);
    };
  }

  window.addEventListener("error", (e) => {
    const where = e.filename ? " (" + e.filename + ":" + e.lineno + ":" + e.colno + ")" : "";
    record("error", [e.error instanceof Error ? "Uncaught " + one(e.error, { left: RAW_MAX }) : String(e.message) + where]);
  });
  window.addEventListener("unhandledrejection", (e) => {
    record("error", ["Unhandled rejection:", e.reason]);
  });

  window.addEventListener("message", (e) => {
    if (e.source !== window) return;
    const d = e.data;
    if (!d || d.source !== TAG || d.type !== "dump-request") return;
    prune(Date.now());
    window.postMessage({ source: TAG, type: "dump", id: d.id, entries: ring.slice() }, window.location.origin);
  });
})();
