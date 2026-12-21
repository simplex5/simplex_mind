import assert from "node:assert/strict";
import { test } from "node:test";

import { BadBase, BadStartUrl, checkedLink, dashboardBase, linkHeaders, parseStartUrl } from "../lib/link.js";

test("the start URL gives the base and the token; port 80 is the URL without a port", () => {
  assert.deepEqual(parseStartUrl("http://127.0.0.1/#token=t80"), { base: "http://127.0.0.1", token: "t80" });
  assert.deepEqual(parseStartUrl("http://localhost:80/#token=t80"), { base: "http://localhost", token: "t80" });
  assert.deepEqual(parseStartUrl("http://127.0.0.1:4317/#token=Ab-_9xYz"), { base: "http://127.0.0.1:4317", token: "Ab-_9xYz" });
  assert.deepEqual(parseStartUrl("  http://localhost:5000/#token=t1\n"), { base: "http://localhost:5000", token: "t1" });
  assert.deepEqual(parseStartUrl("http://127.0.0.1:4317/issues?x=1#token=t2&view=a"), { base: "http://127.0.0.1:4317", token: "t2" });
});

test("anything but a local http dashboard with a token is refused, saying why", () => {
  const cases = {
    "": /paste the URL/,
    "127.0.0.1:4317": /not a URL|runs on/,
    "https://127.0.0.1:4317/#token=t": /runs on http/,
    "http://evil.example/#token=t": /runs on http/,
    "http://127.0.0.2:4317/#token=t": /runs on http/,
    "http://127.0.0.1:4317/": /no token/,
    "http://127.0.0.1:4317/#token=": /no token/,
  };
  for (const [text, why] of Object.entries(cases)) {
    assert.throws(() => parseStartUrl(text), (err) => err instanceof BadStartUrl && why.test(err.message), text);
  }
});

test("the headers carry the token, and the JSON type for a body", () => {
  const link = { base: "http://127.0.0.1:4317", token: "t" };
  assert.deepEqual(linkHeaders(link), { "X-SM-Token": "t" });
  assert.deepEqual(linkHeaders(link, true), { "X-SM-Token": "t", "Content-Type": "application/json" });
});

test("the base the worker checks before every request: http://127.0.0.1:<port> or http://localhost:<port> exactly", () => {
  for (const ok of ["http://127.0.0.1:4317", "http://localhost:5000", "http://127.0.0.1:1", "http://localhost:65535",
                    "http://127.0.0.1", "http://localhost", "http://127.0.0.1:80"]) {
    assert.equal(dashboardBase(ok), ok);
  }
  const refused = [
    "https://evil.example", "http://evil.example:4317", "https://127.0.0.1:4317", "http://127.0.0.1:",
    "http://localhost/", "http://127.0.0.1:4317/", "http://127.0.0.1:4317/api", "http://127.0.0.1:0",
    "http://127.0.0.1:65536", "http://127.0.0.1:04317", "http://127.0.0.1.evil.example:4317",
    "http://localhost.evil.example:4317", "http://user@127.0.0.1:4317", "http://127.0.0.2:4317",
    "HTTP://127.0.0.1:4317", " http://127.0.0.1:4317", "http://[::1]:4317", "", null, undefined, 4317, {},
  ];
  for (const bad of refused) {
    assert.throws(() => dashboardBase(bad), (err) => err instanceof BadBase && /refused: .* is not http:\/\/127\.0\.0\.1:<port>/.test(err.message), String(bad));
  }
});

test("checkedLink: a stored link written by anything but the options page is refused", () => {
  assert.deepEqual(checkedLink({ base: "http://127.0.0.1:4317", token: "t", extra: 1 }), { base: "http://127.0.0.1:4317", token: "t" });
  assert.throws(() => checkedLink({ base: "https://evil.example", token: "t" }), /refused: the dashboard address "https:\/\/evil.example"/);
  assert.throws(() => checkedLink({ base: "http://127.0.0.1:4317", token: "" }), /no token/);
  assert.throws(() => checkedLink(null), /not linked/);
  assert.throws(() => checkedLink("http://127.0.0.1:4317"), /not linked/);
});
