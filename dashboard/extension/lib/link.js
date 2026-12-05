// The link to the dashboard: the start URL the server prints, `http://127.0.0.1:4317/#token=<token>`,
// pasted into the options page. Only a dashboard on this machine is taken (127.0.0.1 or localhost over
// http, the hosts the manifest grants; port 80 is the address without a port), so nothing is ever sent anywhere else. The worker
// checks the stored base again with dashboardBase() before every request (fix round 1, finding 2).

const BASE = /^http:\/\/(?:127\.0\.0\.1|localhost)(?::([0-9]{1,5}))?$/;

export class BadStartUrl extends Error {}
export class BadBase extends Error {}

/**
 * `base` when it is exactly `http://127.0.0.1:<port>` or `http://localhost:<port>` (1-65535), or either
 * without a port (port 80, as URL() writes it); BadBase otherwise.
 */
export function dashboardBase(base) {
  const m = typeof base === "string" ? BASE.exec(base) : null;
  const port = m && m[1] !== undefined ? Number(m[1]) : 80;
  if (!m || port < 1 || port > 65535 || (m[1] !== undefined && String(port) !== m[1])) {
    throw new BadBase("refused: the dashboard address " + JSON.stringify(base ?? null)
                      + " is not http://127.0.0.1:<port> or http://localhost:<port>; paste the start URL again in the options");
  }
  return base;
}

/** The stored link when its base passes dashboardBase() and it has a token; BadBase otherwise. */
export function checkedLink(link) {
  if (!link || typeof link !== "object") throw new BadBase("not linked: paste the dashboard's start URL in the options");
  dashboardBase(link.base);
  if (typeof link.token !== "string" || !link.token) throw new BadBase("not linked: the stored link has no token");
  return { base: link.base, token: link.token };
}

/** `{base, token}` from the pasted start URL; BadStartUrl saying what is wrong otherwise. */
export function parseStartUrl(text) {
  const raw = String(text ?? "").trim();
  if (!raw) throw new BadStartUrl("paste the URL the dashboard printed at start");
  let url;
  try {
    url = new URL(raw);
  } catch {
    throw new BadStartUrl("not a URL: paste the whole line, http://127.0.0.1:4317/#token=...");
  }
  if (url.protocol !== "http:" || !["127.0.0.1", "localhost"].includes(url.hostname)) {
    throw new BadStartUrl("the dashboard runs on http://127.0.0.1 or http://localhost; this URL is " + url.origin);
  }
  const token = new URLSearchParams(url.hash.replace(/^#/, "")).get("token");
  if (!token) throw new BadStartUrl("no token: the URL must end in #token=...");
  return { base: dashboardBase(url.origin), token };
}

/** The headers every request to the dashboard carries. */
export function linkHeaders(link, json = false) {
  const h = { "X-SM-Token": link.token };
  if (json) h["Content-Type"] = "application/json";
  return h;
}
