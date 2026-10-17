// URLs as they may leave the browser (ruling R-D37): scheme, host, port and path; no query string, no
// fragment, no user name or password.

/** `u` without its query string, fragment and credentials; "" when it is not a URL. */
export function stripUrl(u) {
  let url;
  try {
    url = new URL(String(u));
  } catch {
    return "";
  }
  if (url.protocol === "file:") return "file://" + url.host + url.pathname;
  if (url.host === "") return url.protocol;   // data:, about:, blob: without a host - nothing of the rest is kept
  return url.protocol + "//" + url.host + url.pathname;
}

// URLs inside console text (a logged address, a stack frame), ruling R-D37 as extended in fix rounds 1-2,
// the same rule as the server's strip_text_urls (server/captures.py):
// - a URL starts at one of the schemes below and `://`, or is a relative one (`/`, `./`, `../`, `//`) where
//   a reference can start (after white space, a bracket, a quote, `=`, `,`, `:`, `@`, `<` or the start);
//   either runs to the next white space character, whatever it holds (parens, brackets, braces, quotes and
//   backslashes included);
// - its credentials (when it has an authority, `//` at its start or after the scheme's `:`: the authority
//   up to its last `@`; the authority ends at the first `/`, `?` or `#`) are removed;
// - everything from the first `?` or `#` after the host to the URL's end is removed, except a trailing
//   `:line:col` or `:line` (with an optional closing paren) that a stack frame puts there.
// Linear: the pattern's `\S*` takes each run once, a URL is searched only inside itself, and the
// line:col tail is looked for in the run's last LINE_COL_LOOK characters only.
const IN_TEXT = /\b(?:https?|wss?|file|chrome-extension):\/\/\S*|(?<![^\s(\[{"'`=,:@<])\.{0,2}\/\S*/gi;
const LINE_COL = /(?::\d+){1,2}\)?$/;
const LINE_COL_LOOK = 32;

/** One URL of console text without its credentials, query and fragment (a trailing :line:col kept). */
export function reduceTextUrl(token) {
  let url = token;
  let after = 0;   // where the query may start: after the authority, or anywhere in a reference without one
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

/** `text` with every http, https, ws, wss, file and chrome-extension URL in it, and every relative one, reduced (reduceTextUrl). */
export function stripUrlsInText(text) {
  return String(text).replace(IN_TEXT, reduceTextUrl);
}

/** The origin a tab's URL can be opted in as (http and https only), or null. */
export function optInOrigin(u) {
  let url;
  try {
    url = new URL(String(u));
  } catch {
    return null;
  }
  if (url.protocol !== "http:" && url.protocol !== "https:") return null;
  return url.origin;
}

/** The match pattern for an origin: its permission and its content scripts. */
export function originPattern(origin) {
  return origin + "/*";
}
