// page_hook.js and relay.js are classic scripts (content scripts cannot be modules): each runs here in its
// own vm context, the two sharing one fake window, as the page world and the isolated world share the page.

import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import vm from "node:vm";

import { consoleForCapture } from "../lib/console.js";
import { LINES_MAX, RAW_MAX, SOURCE_TAG, TEXT_MAX, WINDOW_MS } from "../lib/limits.js";
import { stripUrlsInText } from "../lib/strip.js";

const HOOK = readFileSync(new URL("../page_hook.js", import.meta.url), "utf8");
const RELAY = readFileSync(new URL("../relay.js", import.meta.url), "utf8");
const T0 = Date.parse("2026-10-17T12:00:00.000Z");

function fakeWindow() {
  const win = new EventTarget();
  win.location = { origin: "http://localhost:5173" };
  win.posted = [];
  win.postMessage = (data, targetOrigin) => {
    win.posted.push({ data, targetOrigin });
    queueMicrotask(() => {
      const ev = new Event("message");
      ev.data = structuredClone(data);   // as the browser clones a posted message
      ev.source = win;
      win.dispatchEvent(ev);
    });
  };
  return win;
}

function page(win = fakeWindow()) {
  const calls = [];
  const original = {};
  for (const k of ["error", "warn", "log", "info"]) original[k] = (...args) => calls.push([k, ...args]);
  const ctx = vm.createContext({ window: win, console: original, clock: { now: T0 } });
  vm.runInContext("Date.now = () => clock.now;", ctx);
  vm.runInContext(HOOK, ctx);
  const dump = async () => {
    const got = new Promise((resolve) => {
      win.addEventListener("message", function on(e) {
        if (e.data?.type === "dump") {
          win.removeEventListener("message", on);
          resolve(e.data);
        }
      });
    });
    win.postMessage({ source: SOURCE_TAG, type: "dump-request", id: "r1" }, win.location.origin);
    return got;
  };
  return { win, ctx, calls, dump, run: (code) => vm.runInContext(code, ctx) };
}

test("the wrapped console still calls the page's own console, and records each kind", async () => {
  const p = page();
  p.run(`console.log("a", 1, {k: [2]}); console.warn("w"); console.error(new Error("boom")); console.info(null, undefined);`);
  assert.deepEqual(p.calls.map((c) => c[0]), ["log", "warn", "error", "info"]);
  const d = await p.dump();
  assert.equal(d.source, SOURCE_TAG);
  assert.equal(d.id, "r1");
  assert.deepEqual(d.entries.map((e) => [e.kind, e.text.split("\n")[0]]), [
    ["log", 'a 1 {"k": [2]}'], ["warn", "w"], ["error", "Error: boom"], ["info", "null undefined"],
  ]);
  assert.equal(d.entries[0].at, T0);
});

test("uncaught errors and unhandled rejections are recorded as errors", async () => {
  const p = page();
  const err = new Event("error");
  Object.assign(err, { message: "Uncaught TypeError: x is undefined", filename: "http://localhost:5173/app.js", lineno: 3, colno: 9 });
  p.win.dispatchEvent(err);
  const rej = new Event("unhandledrejection");
  rej.reason = p.run(`new Error("nope")`);
  p.win.dispatchEvent(rej);
  const d = await p.dump();
  assert.equal(d.entries[0].text, "Uncaught TypeError: x is undefined (http://localhost:5173/app.js:3:9)");
  assert.match(d.entries[1].text, /^Unhandled rejection: Error: nope/);
  assert.deepEqual(d.entries.map((e) => e.kind), ["error", "error"]);
});

test("the ring keeps 30 s and at most 200 lines of at most 8,000 characters (the worker caps at 2,000)", async () => {
  const p = page();
  p.run(`console.log("old")`);
  p.ctx.clock.now = T0 + WINDOW_MS + 1;
  p.run(`console.log("x".repeat(${4 * TEXT_MAX + 10}))`);
  let d = await p.dump();
  assert.equal(d.entries.length, 1);
  assert.equal(d.entries[0].text.length, 4 * TEXT_MAX);
  p.run(`for (let i = 0; i < ${LINES_MAX + 5}; i++) console.log("n" + i)`);
  d = await p.dump();
  assert.equal(d.entries.length, LINES_MAX);
  assert.equal(d.entries.at(-1).text, "n" + (LINES_MAX + 4));
});

test("a circular object or a function does not break the page", async () => {
  const p = page();
  p.run(`const o = {}; o.self = o; console.log(o, function named() {})`);
  const d = await p.dump();
  assert.equal(d.entries[0].text, '{"self": [circular]} [function named]');
  assert.equal(p.calls.length, 1);
});

test("injected twice, the console is wrapped once", async () => {
  const p = page();
  p.run(HOOK);
  p.run(`console.log("once")`);
  const d = await p.dump();
  assert.equal(d.entries.length, 1);
});

test("the relay answers the worker with the page's ring, and ignores other messages", async () => {
  const p = page();
  p.run(`console.error("from the page")`);
  let listener = null;
  const rctx = vm.createContext({
    window: p.win, setTimeout, clearTimeout, crypto: { randomUUID: () => "id-1" },
    chrome: { runtime: { onMessage: { addListener: (fn) => { listener = fn; } } } },
  });
  vm.runInContext(RELAY, rctx);
  assert.equal(listener({ type: "other" }, {}, () => {}), false);
  // a forged reply with another id is not taken
  const answer = new Promise((resolve) => assert.equal(listener({ type: "sm-dump" }, {}, resolve), true));
  p.win.postMessage({ source: SOURCE_TAG, type: "dump", id: "forged", entries: [{ at: 1, kind: "log", text: "fake" }] }, "*");
  const got = JSON.parse(JSON.stringify(await answer));   // made in the relay's realm
  assert.equal(got.ok, true);
  assert.deepEqual(got.entries.map((e) => e.text), ["from the page"]);
  assert.equal(p.win.posted.find((m) => m.data.type === "dump-request").targetOrigin, "http://localhost:5173");
});

test("the relay answers with no entries when the page does not reply within 1 s", async () => {
  const win = fakeWindow();   // no page hook in this page
  let listener = null;
  const rctx = vm.createContext({
    window: win, setTimeout, clearTimeout, crypto: { randomUUID: () => "id-2" },
    chrome: { runtime: { onMessage: { addListener: (fn) => { listener = fn; } } } },
  });
  vm.runInContext(RELAY, rctx);
  const got = JSON.parse(JSON.stringify(await new Promise((resolve) => listener({ type: "sm-dump" }, {}, resolve))));
  assert.deepEqual(got, { ok: false, entries: [] });
});

test("page_hook.js, relay.js and lib/limits.js carry the same source tag", () => {
  for (const src of [HOOK, RELAY]) assert.ok(src.includes(`const TAG = "${SOURCE_TAG}";`));
});

test("the serialiser does not call toJSON or an accessor's getter, and stops at 4 levels and 50 keys or items", async () => {
  const p = page();
  p.run(`
    globalThis.touched = [];
    const o = { toJSON() { touched.push("toJSON"); return 1; }, get secret() { touched.push("getter"); return 2; }, n: 1 };
    console.log(o);
    console.log({ a: { b: { c: { d: { e: 1 } } } } });
    console.log(Array.from({ length: 60 }, (_, i) => i));
    console.log(new Map([[1, 2]]), new Date(0), [undefined, null, 1n]);
  `);
  assert.deepEqual([...p.run("touched")], []);
  const d = await p.dump();
  assert.equal(d.entries[0].text, '{"toJSON": [function toJSON], "secret": [getter], "n": 1}');
  assert.equal(d.entries[1].text, '{"a": {"b": {"c": {"d": [object Object]}}}}');
  assert.equal(d.entries[2].text, "[" + Array.from({ length: 50 }, (_, i) => i).join(", ") + ", ...]");
  assert.equal(d.entries[3].text, "[object Map] 1970-01-01T00:00:00.000Z [undefined, null, 1]");
});

test("a huge value costs bounded work: a 1,000,000-item array and a 1 MB string log in under 50 ms", async () => {
  const p = page();
  p.run(`globalThis.big = new Array(1e6).fill({ x: "y".repeat(100) }); globalThis.str = "z".repeat(1e6);`);
  const t0 = performance.now();
  p.run(`console.log(big); console.log(str, big);`);
  const ms = performance.now() - t0;
  assert.ok(ms < 50, ms.toFixed(1) + " ms");
  const d = await p.dump();
  assert.ok(d.entries[0].text.length <= RAW_MAX);
  assert.equal(d.entries[1].text.length, RAW_MAX);
});

test("page_hook.js and relay.js bound lines with the RAW_MAX and LINES_MAX of lib/limits.js", () => {
  for (const src of [HOOK, RELAY]) {
    assert.ok(src.includes(`const RAW_MAX = ${RAW_MAX};`));
    assert.ok(src.includes(`const LINES_MAX = ${LINES_MAX};`));
  }
});

function relayIn(win) {
  let listener = null;
  const rctx = vm.createContext({
    window: win, setTimeout, clearTimeout, crypto: { randomUUID: () => "id-r" },
    chrome: { runtime: { onMessage: { addListener: (fn) => { listener = fn; } } } },
  });
  vm.runInContext(RELAY, rctx);
  return (msg) => new Promise((resolve) => listener(msg, {}, resolve)).then((a) => JSON.parse(JSON.stringify(a)));
}

test("the relay keeps of a reply the newest 200 entries, only {at, kind, text}, text cut to 8,000", async () => {
  const win = fakeWindow();
  win.addEventListener("message", (e) => {   // a page that answers with too much
    if (e.data?.type !== "dump-request") return;
    const entries = Array.from({ length: 500 }, (_, i) => ({ at: i, kind: "log".repeat(9), text: "t" + i, extra: "x" }));
    entries[499].text = "q".repeat(RAW_MAX + 100);
    entries[498].text = { obj: 1 };
    win.postMessage({ source: SOURCE_TAG, type: "dump", id: e.data.id, entries }, "*");
  });
  const got = await relayIn(win)({ type: "sm-dump" });
  assert.equal(got.ok, true);
  assert.equal(got.entries.length, LINES_MAX);
  assert.deepEqual(got.entries[0], { at: 300, kind: "logloglo", text: "t300" });
  assert.equal(got.entries[198].text, "");
  assert.equal(got.entries[199].text.length, RAW_MAX);
});

test("the relay gives up after 20 tagged messages in one request and answers with nothing", async () => {
  const win = fakeWindow();
  win.addEventListener("message", (e) => {   // a page that floods tagged messages before any real reply
    if (e.data?.type !== "dump-request") return;
    for (let i = 0; i < 1000; i++) win.postMessage({ source: SOURCE_TAG, type: "noise", id: e.data.id }, "*");
    win.postMessage({ source: SOURCE_TAG, type: "dump", id: e.data.id, entries: [{ at: 1, kind: "log", text: "late" }] }, "*");
  });
  const t0 = performance.now();
  const got = await relayIn(win)({ type: "sm-dump" });
  assert.deepEqual(got, { ok: false, entries: [] });
  assert.ok(performance.now() - t0 < 500, "answered at once, not after the 1 s wait");
});

test("a logged object's strings and keys have their URLs reduced as it is written, and the rest of it survives the worker's pass", async () => {
  const p = page();
  p.run(`
    console.log([{ url: "https://h/a?x=SECRET1", status: 500 }, { url: "https://h/b", status: 404, color: "#fff", q: "why?" }]);
    console.log({ "https://h/k?key=SECRET2": "v", note: "see https://h/c?t=SECRET3 then" });
    const e = new Error("inner"); e.stack = "Error: inner\\n    at f (https://h/a.js?v=SECRET4:5:6)\\n    at g (https://h/b.js:7:8)";
    console.log({ err: e });
  `);
  const d = await p.dump();
  const page0 = d.entries.map((e) => e.text);
  assert.deepEqual(page0, [
    '[{"url": "https://h/a", "status": 500}, {"url": "https://h/b", "status": 404, "color": "#fff", "q": "why?"}]',
    '{"https://h/k": "v", "note": "see https://h/c then"}',
    '{"err": "Error: inner\\n    at f (https://h/a.js:5:6)\\n    at g (https://h/b.js:7:8)"}',
  ]);
  // the worker's whitespace pass over the whole line changes none of them
  const sent = consoleForCapture(d.entries, T0).map((e) => e.text);
  assert.deepEqual(sent, page0);
  assert.doesNotMatch(sent.join(" "), /SECRET/);
});

test("page_hook.js reduces a URL in an object's string exactly as lib/strip.js does", async () => {
  const corpus = [
    "see https://en.wikipedia.org/wiki/Foo_(bar)?token=S1 now", "https://h/items[0]?token=S2", "http://h/p'?token=S8",
    "http://u:p(w@h/x?token=S3", "    at f (https://h/a.js?v=[1]&k={2}:5:6)", "http://[::1?token=S6", "file:///x.js?q=1:3:4",
    "wss://u:p@rt.example.com/live?auth=t", "http://a:b@c@host.example/p", "two: http://a/1?x http://b/2?y", "no url", "http://@h/?a",
    "fetch failed: /api/session?token=abc123 500", "redirect to ./cb?code=XYZ", "GET //cdn.x.com/a.js?sig=S",
    "load=../a/b?k=S#x done", "//u:p@cdn.test/x.js?k=S", "/a//b@c?k=S", "a/b?c and here?x=1",
  ];
  const p = page();
  p.ctx.corpus = corpus;
  p.run(`for (const c of corpus) console.log({ k: c })`);
  const d = await p.dump();
  assert.deepEqual(d.entries.map((e) => e.text), corpus.map((c) => '{"k": ' + JSON.stringify(stripUrlsInText(c)) + "}"));
});
