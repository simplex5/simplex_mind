import assert from "node:assert/strict";
import { test } from "node:test";

import { contextBody, contextUrl } from "../lib/body.js";

const NOW = Date.parse("2026-10-17T12:00:00.000Z");

test("the POST body has exactly the contract's shape", () => {
  const body = contextBody({
    consoleEntries: [{ at: NOW - 1000, kind: "error", text: "boom" }, { at: NOW - 40000, kind: "log", text: "old" }],
    networkEntries: [{ method: "GET", url: "http://localhost:5173/api?k=v", status: 404, ms: 12 }],
    pageUrl: "http://localhost:5173/items/3?session=s#tab",
    now: NOW,
  });
  assert.deepEqual(body, {
    console: [{ time: "2026-10-17T11:59:59.000Z", kind: "error", text: "boom" }],
    network: [{ method: "GET", url: "http://localhost:5173/api", status: 404, ms: 12 }],
    page: { origin: "http://localhost:5173", url: "http://localhost:5173/items/3" },
    window_s: 30,
  });
  assert.deepEqual(Object.keys(body), ["console", "network", "page", "window_s"]);
  assert.doesNotMatch(JSON.stringify(body), /session=|k=v|#tab/);
});

test("credentials are stripped from the page URL and from request URLs", () => {
  const body = contextBody({
    consoleEntries: [],
    networkEntries: [{ method: "GET", url: "https://me:pw@api.example.com/v1?x=1", status: 200, ms: 3 }],
    pageUrl: "http://me:pw@localhost:5173/a?b=c#d",
    now: NOW,
  });
  assert.equal(body.page.url, "http://localhost:5173/a");
  assert.equal(body.page.origin, "http://localhost:5173");
  assert.equal(body.network[0].url, "https://api.example.com/v1");
  assert.doesNotMatch(JSON.stringify(body), /me:|pw/);
});

test("an empty tab still gives the whole shape", () => {
  assert.deepEqual(contextBody({ consoleEntries: [], networkEntries: [], pageUrl: "about:blank", now: NOW }), {
    console: [], network: [], page: { origin: "", url: "about:" }, window_s: 30,
  });
});

test("the route address encodes the capture id", () => {
  assert.equal(contextUrl("http://127.0.0.1:4317", "c0123456789ab"), "http://127.0.0.1:4317/api/captures/c0123456789ab/context");
  assert.equal(contextUrl("http://127.0.0.1:4317", "../x"), "http://127.0.0.1:4317/api/captures/..%2Fx/context");
});
