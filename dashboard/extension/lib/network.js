// The service worker's per-tab buffer of requests (R-D35), fed by chrome.webRequest's details objects.
// A URL is stripped as it is recorded (R-D37), so nothing unstripped is held. A request counts once it
// has ended (onCompleted: its status; onErrorOccurred: status 0), timed from its first onBeforeRequest
// (a redirect keeps the same requestId and its first start) to its end, both the events' own timeStamp.

import { stripUrl } from "./strip.js";
import { WINDOW_MS } from "./limits.js";

const PENDING_MAX_MS = 10 * 60 * 1000;   // a request still open after 10 minutes is forgotten

export class NetworkLog {
  constructor() {
    this.pending = new Map();   // requestId -> {tabId, method, start}
    this.done = new Map();      // tabId -> [{at, method, url, status, ms}], oldest first
  }

  /** onBeforeRequest. */
  begin(d) {
    if (!d || d.tabId < 0) return;
    const was = this.pending.get(d.requestId);
    this.pending.set(d.requestId, { tabId: d.tabId, method: d.method, start: was ? was.start : d.timeStamp });
    for (const [id, p] of this.pending) {
      if (d.timeStamp - p.start > PENDING_MAX_MS) this.pending.delete(id);
    }
  }

  /** onCompleted (status = statusCode) or onErrorOccurred (status = 0). */
  end(d, status) {
    if (!d) return;
    const p = this.pending.get(d.requestId);
    if (!p) return;
    this.pending.delete(d.requestId);
    const list = this.done.get(p.tabId) ?? [];
    list.push({
      at: d.timeStamp,
      method: String(d.method || p.method || ""),
      url: stripUrl(d.url),
      status: Number.isInteger(status) ? status : 0,
      ms: Math.max(0, Math.round(d.timeStamp - p.start)),
    });
    this.done.set(p.tabId, prune(list, d.timeStamp));
  }

  /** The tab's requests that ended in the last WINDOW_MS before `now`: `{method, url, status, ms}`, oldest first. */
  entries(tabId, now) {
    const list = prune(this.done.get(tabId) ?? [], now);
    this.done.set(tabId, list);
    return list.filter((e) => e.at <= now).map(({ method, url, status, ms }) => ({ method, url, status, ms }));
  }

  /** A closed or opted-out tab: drop what it holds. */
  forget(tabId) {
    this.done.delete(tabId);
    for (const [id, p] of this.pending) {
      if (p.tabId === tabId) this.pending.delete(id);
    }
  }
}

function prune(list, now) {
  const from = now - WINDOW_MS;
  let i = 0;
  while (i < list.length && list[i].at < from) i++;
  return i ? list.slice(i) : list;
}
