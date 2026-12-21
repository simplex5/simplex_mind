import assert from "node:assert/strict";
import { test } from "node:test";

import { WINDOW_MS } from "../lib/limits.js";
import { NetworkLog } from "../lib/network.js";

const T = 1_000_000;

function req(id, tabId, url, timeStamp, method = "GET") {
  return { requestId: id, tabId, url, timeStamp, method };
}

test("a completed request: method, stripped URL, status, ms from its own timestamps", () => {
  const log = new NetworkLog();
  log.begin(req("1", 7, "http://localhost:5173/api/items?token=abc#x", T, "POST"));
  log.end(req("1", 7, "http://localhost:5173/api/items?token=abc#x", T + 123.6, "POST"), 500);
  assert.deepEqual(log.entries(7, T + 200), [{ method: "POST", url: "http://localhost:5173/api/items", status: 500, ms: 124 }]);
});

test("credentials in a request URL never reach the buffer (R-D37 as extended)", () => {
  const log = new NetworkLog();
  log.begin(req("u", 7, "http://user:pass@localhost:5173/api?k=v#f", T));
  log.end(req("u", 7, "http://user:pass@localhost:5173/api?k=v#f", T + 3), 200);
  assert.equal(log.entries(7, T + 3)[0].url, "http://localhost:5173/api");
  assert.doesNotMatch(JSON.stringify([...log.done.values()]), /user|pass/);
});

test("a failed request has status 0", () => {
  const log = new NetworkLog();
  log.begin(req("2", 7, "http://localhost:9/down", T));
  log.end(req("2", 7, "http://localhost:9/down", T + 5), 0);
  assert.equal(log.entries(7, T + 10)[0].status, 0);
});

test("nothing unstripped is held: the buffer itself has no query string", () => {
  const log = new NetworkLog();
  log.begin(req("3", 7, "http://h/a?secret=1", T));
  log.end(req("3", 7, "http://h/a?secret=1", T + 1), 200);
  assert.doesNotMatch(JSON.stringify([...log.done.values()]), /secret/);
});

test("per tab, and the window is the last 30 s by when a request ended", () => {
  const log = new NetworkLog();
  log.begin(req("a", 1, "http://h/old", T));
  log.end(req("a", 1, "http://h/old", T + 10), 200);
  log.begin(req("b", 1, "http://h/new", T + 20));
  log.end(req("b", 1, "http://h/new", T + WINDOW_MS + 10), 200);
  log.begin(req("c", 2, "http://h/other", T));
  log.end(req("c", 2, "http://h/other", T + 1), 200);
  assert.deepEqual(log.entries(1, T + WINDOW_MS + 10).map((e) => e.url), ["http://h/old", "http://h/new"]);
  assert.deepEqual(log.entries(1, T + WINDOW_MS + 11).map((e) => e.url), ["http://h/new"]);
  assert.deepEqual(log.entries(2, T + 2).map((e) => e.url), ["http://h/other"]);
});

test("a redirect keeps its first start; the final URL is recorded", () => {
  const log = new NetworkLog();
  log.begin(req("r", 1, "http://h/login?next=/x", T));
  log.begin(req("r", 1, "http://h/x", T + 40));
  log.end(req("r", 1, "http://h/x", T + 100), 200);
  assert.deepEqual(log.entries(1, T + 100), [{ method: "GET", url: "http://h/x", status: 200, ms: 100 }]);
});

test("non-tab requests, unknown ends and still-open requests are not entries; forget drops a tab", () => {
  const log = new NetworkLog();
  log.begin(req("x", -1, "http://127.0.0.1:4317/api/captures", T));
  log.end(req("x", -1, "http://127.0.0.1:4317/api/captures", T + 1), 200);
  log.end(req("nobegin", 1, "http://h/a", T + 1), 200);
  log.begin(req("open", 1, "http://h/slow", T));
  assert.deepEqual(log.entries(1, T + 2), []);
  assert.deepEqual(log.entries(-1, T + 2), []);
  log.forget(1);
  assert.equal(log.pending.size, 0);
});
