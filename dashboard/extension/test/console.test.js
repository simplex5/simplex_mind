import assert from "node:assert/strict";
import { test } from "node:test";

import { capText, consoleForCapture } from "../lib/console.js";
import { LINES_MAX, TEXT_MAX, WINDOW_MS } from "../lib/limits.js";

const NOW = Date.parse("2026-10-17T12:00:00.000Z");

test("the window is the last 30 s: an entry exactly 30 s old stays, one a millisecond older goes", () => {
  const got = consoleForCapture([
    { at: NOW - WINDOW_MS - 1, kind: "log", text: "too old" },
    { at: NOW - WINDOW_MS, kind: "warn", text: "edge" },
    { at: NOW, kind: "error", text: "now" },
    { at: NOW + 1, kind: "log", text: "future" },
  ], NOW);
  assert.deepEqual(got, [
    { time: "2026-10-17T11:59:30.000Z", kind: "warn", text: "edge" },
    { time: "2026-10-17T12:00:00.000Z", kind: "error", text: "now" },
  ]);
});

test("each line is capped at 2,000 characters", () => {
  const got = consoleForCapture([{ at: NOW, kind: "log", text: "x".repeat(TEXT_MAX + 500) }], NOW);
  assert.equal(got[0].text.length, TEXT_MAX);
  assert.equal(capText("short"), "short");
  assert.equal(capText(42), "42");
});

test("at most 200 lines, the newest, oldest first", () => {
  const entries = [];
  for (let i = 0; i < LINES_MAX + 50; i++) entries.push({ at: NOW - 20000 + i, kind: "log", text: "line " + i });
  const got = consoleForCapture(entries.reverse(), NOW);
  assert.equal(got.length, LINES_MAX);
  assert.equal(got[0].text, "line 50");
  assert.equal(got.at(-1).text, "line 249");
});

test("what the page hands over is checked: bad entries dropped, unknown kinds become log", () => {
  const got = consoleForCapture([null, "x", { at: "soon", kind: "log", text: "t" }, { at: NOW, kind: "debug", text: 7 }], NOW);
  assert.deepEqual(got, [{ time: "2026-10-17T12:00:00.000Z", kind: "log", text: "7" }]);
  assert.deepEqual(consoleForCapture(undefined, NOW), []);
});

test("URLs in a line are reduced before the cap, so a long query does not use up the 2,000", () => {
  const frame = "at http://localhost:4398/index.html?session=s1:10:33";
  const got = consoleForCapture([
    { at: NOW, kind: "error", text: "Error: x\n    " + frame },
    { at: NOW, kind: "log", text: "http://h/a?" + "q".repeat(3000) + " tail" },
  ], NOW);
  assert.equal(got[0].text, "Error: x\n    at http://localhost:4398/index.html:10:33");
  assert.equal(got[1].text, "http://h/a tail");
});
