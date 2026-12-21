// Which captures get the context on their own (R-D35): a new capture that lands within 5 s.
//
// A capture's `time` is its screenshot's own (the watched file's modification time, an upload's
// arrival). The dashboard's watcher imports a file 2-4 s after that (it looks every 2 s and waits for
// the size to hold still over two looks), and the extension looks every POLL_MS on top. So the 5 s is
// counted back from the extension's previous look, not from this one: the extension's own gap between
// looks does not eat into it. The previous look counts as at most two POLL_MS ago, so a worker that
// slept a long while does not open the window wide; the first look counts back from now.

import { MATCH_MS, POLL_MS, SENT_KEEP } from "./limits.js";

/**
 * The captures (`{id, time}` as GET /api/captures lists them) to send to at `now` (ms): not in `sent`,
 * with a time from `max(since ?? now, now - 2 * POLL_MS) - MATCH_MS` up to `now + MATCH_MS`.
 */
export function capturesToSend(captures, { now, since = null, sent = new Set() }) {
  const look = Math.max(since ?? now, now - 2 * POLL_MS);
  const from = look - MATCH_MS;
  const to = now + MATCH_MS;
  return (Array.isArray(captures) ? captures : []).filter((c) => {
    if (!c || typeof c.id !== "string" || sent.has(c.id)) return false;
    const t = Date.parse(c.time);
    return Number.isFinite(t) && t >= from && t <= to;
  });
}

/** `sent` with `id` added, keeping the newest SENT_KEEP ids (oldest first). */
export function rememberSent(sent, id) {
  const list = (Array.isArray(sent) ? sent : []).filter((s) => s !== id);
  list.push(id);
  return list.slice(-SENT_KEEP);
}
