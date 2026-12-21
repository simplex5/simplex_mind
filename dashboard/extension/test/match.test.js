import assert from "node:assert/strict";
import { test } from "node:test";

import { MATCH_MS, POLL_MS, SENT_KEEP } from "../lib/limits.js";
import { capturesToSend, rememberSent } from "../lib/match.js";

const NOW = Date.parse("2026-10-17T12:00:00.000Z");
const at = (ms) => new Date(NOW + ms).toISOString();
const ids = (list) => list.map((c) => c.id);

test("first look: a capture within 5 s of now is sent, an older one is not", () => {
  const list = [{ id: "c1", time: at(-MATCH_MS) }, { id: "c2", time: at(-MATCH_MS - 1) }, { id: "c3", time: at(-1000) }];
  assert.deepEqual(ids(capturesToSend(list, { now: NOW })), ["c1", "c3"]);
});

test("the 5 s counts back from the previous look, so the 2 s between looks does not eat into it", () => {
  // previous look 2 s ago: a screenshot taken 6.5 s ago that the watcher imported since is still new
  const list = [{ id: "c1", time: at(-6500) }, { id: "c2", time: at(-POLL_MS - MATCH_MS - 1) }];
  assert.deepEqual(ids(capturesToSend(list, { now: NOW, since: NOW - POLL_MS })), ["c1"]);
});

test("a previous look long ago counts as two looks ago: a sleeping worker does not widen the window", () => {
  const list = [{ id: "old", time: at(-60000) }, { id: "edge", time: at(-2 * POLL_MS - MATCH_MS) }];
  assert.deepEqual(ids(capturesToSend(list, { now: NOW, since: NOW - 120000 })), ["edge"]);
});

test("sent once: an id already sent is never matched again", () => {
  const list = [{ id: "c1", time: at(-100) }];
  assert.deepEqual(ids(capturesToSend(list, { now: NOW, sent: new Set(["c1"]) })), []);
  let sent = rememberSent([], "c1");
  sent = rememberSent(sent, "c1");
  assert.deepEqual(sent, ["c1"]);
  assert.deepEqual(ids(capturesToSend(list, { now: NOW, since: NOW - POLL_MS, sent: new Set(sent) })), []);
});

test("a time that cannot be read, or far in the future, is not matched; a bad list is empty", () => {
  const list = [{ id: "c1", time: "yesterday" }, { id: "c2", time: at(MATCH_MS + 1) }, { id: 3, time: at(0) }, null];
  assert.deepEqual(capturesToSend(list, { now: NOW }), []);
  assert.deepEqual(capturesToSend({ error: "x" }, { now: NOW }), []);
});

test("rememberSent keeps the newest 200 ids", () => {
  let sent = [];
  for (let i = 0; i < SENT_KEEP + 5; i++) sent = rememberSent(sent, "c" + i);
  assert.equal(sent.length, SENT_KEEP);
  assert.equal(sent[0], "c5");
  assert.equal(sent.at(-1), "c" + (SENT_KEEP + 4));
});
