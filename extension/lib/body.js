// The body of POST /api/captures/:id/context (the contract piece 8a serves):
// {console: [{time, kind, text}], network: [{method, url, status, ms}], page: {origin, url}, window_s}.

import { consoleForCapture } from "./console.js";
import { WINDOW_S } from "./limits.js";
import { optInOrigin, stripUrl } from "./strip.js";

/** The context of a tab at `now`: its page's console entries, its network entries, its URL. */
export function contextBody({ consoleEntries, networkEntries, pageUrl, now }) {
  return {
    console: consoleForCapture(consoleEntries, now),
    network: (Array.isArray(networkEntries) ? networkEntries : []).map((e) => ({
      method: String(e.method),
      url: stripUrl(e.url),
      status: Number.isInteger(e.status) ? e.status : 0,
      ms: Number.isFinite(e.ms) ? Math.max(0, Math.round(e.ms)) : 0,
    })),
    page: { origin: optInOrigin(pageUrl) ?? "", url: stripUrl(pageUrl) },
    window_s: WINDOW_S,
  };
}

/** The capture route's address for capture `id` on the linked dashboard. */
export function contextUrl(base, id) {
  return base + "/api/captures/" + encodeURIComponent(id) + "/context";
}
