import assert from "node:assert/strict";
import { test } from "node:test";

import { optInOrigin, originPattern, stripUrl, stripUrlsInText } from "../lib/strip.js";

test("stripUrl drops the query string, the fragment and credentials, keeps the port and path", () => {
  assert.equal(stripUrl("http://localhost:5173/api/items?token=abc&x=1#frag"), "http://localhost:5173/api/items");
  assert.equal(stripUrl("https://user:secret@example.com/a/b/?q=1"), "https://example.com/a/b/");
  assert.equal(stripUrl("https://example.com"), "https://example.com/");
  assert.equal(stripUrl("ws://127.0.0.1:8000/socket?key=k"), "ws://127.0.0.1:8000/socket");
});

test("stripUrl keeps only the scheme of a URL without a host, and empties what is not a URL", () => {
  assert.equal(stripUrl("data:text/plain;base64,c2VjcmV0"), "data:");
  assert.equal(stripUrl("blob:http://localhost/0b0e-uuid"), "blob:");
  assert.equal(stripUrl("not a url"), "");
  assert.equal(stripUrl(undefined), "");
});

test("optInOrigin takes http and https pages only", () => {
  assert.equal(optInOrigin("http://localhost:5173/app?x=1"), "http://localhost:5173");
  assert.equal(optInOrigin("https://app.example.com/"), "https://app.example.com");
  assert.equal(optInOrigin("chrome://extensions/"), null);
  assert.equal(optInOrigin("file:///tmp/a.html"), null);
  assert.equal(optInOrigin(""), null);
  assert.equal(originPattern("http://localhost:5173"), "http://localhost:5173/*");
});

test("stack frames: the page's query string goes, the trailing :line:col stays (the line the headless run sent)", () => {
  assert.equal(
    stripUrlsInText("Unhandled rejection: Error: rejected on purpose\n    at http://localhost:4398/index.html?session=s1:10:33"),
    "Unhandled rejection: Error: rejected on purpose\n    at http://localhost:4398/index.html:10:33");
  assert.equal(stripUrlsInText("    at load (https://app.example.com/main.js?v=3#x:120:7)"),
    "    at load (https://app.example.com/main.js:120:7)");
  assert.equal(stripUrlsInText("    at f (https://h/a.js?v=[1]&k={2}:5:6)\n    at g (https://h/b.js:7:8)"),
    "    at f (https://h/a.js:5:6)\n    at g (https://h/b.js:7:8)");
  assert.equal(stripUrlsInText("at http://h/a.js?x=1:42"), "at http://h/a.js:42");
  assert.equal(stripUrlsInText("at http://h/a.js:10:33"), "at http://h/a.js:10:33");   // no query: the path is kept as it is
});

test("a query runs to the next white space whatever it holds: brackets, braces, parens, quotes, backslashes", () => {
  const cases = {
    "GET https://api.example.com/v1/items?filter[owner]=me&api_key=SECRET1 failed": "GET https://api.example.com/v1/items failed",
    "http://localhost:5173/api?ids[]=1&token=SECRET2": "http://localhost:5173/api",
    'https://h/cb?state={"a":1}&code=SECRET3 done': "https://h/cb done",
    "https://h/x?next=(SECRET4)": "https://h/x",
    "https://h/page#access_token='SECRET5'": "https://h/page",
    "https://h/p?a=\\x\\SECRET6\tnext": "https://h/p\tnext",
    '{"url":"https://h/p?sig=SECRET7","n":1} after': '{"url":"https://h/p after',
    "'http://h/q?a=SECRET8' and (http://h/r#SECRET9)": "'http://h/q and (http://h/r",
  };
  for (const [text, want] of Object.entries(cases)) {
    const got = stripUrlsInText(text);
    assert.equal(got, want, text);
    assert.doesNotMatch(got, /SECRET/, text);
  }
});

test("a URL runs from its scheme to the next white space: a paren, bracket, quote or backslash in the path or authority does not end it", () => {
  const cases = {
    "see https://en.wikipedia.org/wiki/Foo_(bar)?token=S1 now": "see https://en.wikipedia.org/wiki/Foo_(bar) now",
    "https://h/items[0]?token=S2": "https://h/items[0]",
    "http://h/p'?token=S8": "http://h/p'",
    "http://u:p(w@h/x?token=S3": "http://h/x",
    "https://h/app/(main)/page-x.js?v=S10:3:4": "https://h/app/(main)/page-x.js:3:4",
    'https://h/a"b?token=S11': 'https://h/a"b',
    "https://h/a\\b?token=S12 x": "https://h/a\\b x",
    "https://h/{id}?token=S13": "https://h/{id}",
    "http://[::1?token=S6": "http://[::1",
    "http://u:p@[::1]:8080/x?token=S14": "http://[::1]:8080/x",
  };
  for (const [text, want] of Object.entries(cases)) {
    const got = stripUrlsInText(text);
    assert.equal(got, want, text);
    assert.doesNotMatch(got, /S\d+|p\(w|u:p/, text);
  }
});

test("the ruling's keep rule: a numeric tail of a removed query is kept as :line", () => {
  assert.equal(stripUrlsInText("http://h/?pin=x:123456"), "http://h/:123456");
});

test("every scheme the ruling names is reduced: http, https, ws, wss, file, chrome-extension; credentials go", () => {
  const cases = {
    "GET http://user:pw@localhost:5173/api?token=abc#f failed": "GET http://localhost:5173/api failed",
    "HTTPS://Example.com/a?b=1": "HTTPS://Example.com/a",
    "ws://127.0.0.1:8000/socket?key=k": "ws://127.0.0.1:8000/socket",
    "wss://u:p@rt.example.com/live?auth=t": "wss://rt.example.com/live",
    "at file:///home/me/app/x.js?q=1:3:4": "at file:///home/me/app/x.js:3:4",
    "chrome-extension://abcdefghijklmnopabcdefghijklmnop/page.js?x=1:9:2": "chrome-extension://abcdefghijklmnopabcdefghijklmnop/page.js:9:2",
    "http://[::1]:8080/v?x=1": "http://[::1]:8080/v",
    "http://a:b@c@host.example/p": "http://host.example/p",
    "bad http://u:p@exa mple": "bad http://exa mple",
  };
  for (const [text, want] of Object.entries(cases)) assert.equal(stripUrlsInText(text), want, text);
});

test("relative URLs (/, ./, ../, //) lose their query as on the server: the review's three probes, then the server's own cases", () => {
  // each expected value is what server/captures.py strip_text_urls gives for the same text
  const cases = {
    "fetch failed: /api/session?token=abc123 500": "fetch failed: /api/session 500",
    "redirect to ./cb?code=XYZ": "redirect to ./cb",
    "GET //cdn.x.com/a.js?sig=S": "GET //cdn.x.com/a.js",
    "fetch /api/passes?key=SECRET failed": "fetch /api/passes failed",
    "at f (./src/a.js?t=SECRET:3:4)": "at f (./src/a.js:3:4)",
    "load=../a/b?k=SECRET#x done": "load=../a/b done",
    "//u:p@cdn.test/x.js?k=SECRET": "//cdn.test/x.js",
    "[/api/x#SECRET]": "[/api/x",
    "<img src=/a.png?k=SECRET>": "<img src=/a.png",
    '"/q?k=SECRET"': '"/q',
    "/a//b@c?k=SECRET": "/a//b@c",
    // another scheme's URL is reduced too: its `//...` after the `:` is a reference by the relative rule
    "ftp://u:p@a.test/f?x=SECRET stay": "ftp://a.test/f stay",
  };
  for (const [text, want] of Object.entries(cases)) {
    const got = stripUrlsInText(text);
    assert.equal(got, want, text);
    assert.doesNotMatch(got, /SECRET|abc123|XYZ|sig=/, text);
  }
});

test("what is not a query is untouched: ports, paths, punctuation, other schemes, plain text", () => {
  assert.equal(stripUrlsInText("listening on http://localhost:4398"), "listening on http://localhost:4398");
  assert.equal(stripUrlsInText("see http://h/a. Then go."), "see http://h/a. Then go.");
  assert.equal(stripUrlsInText('{"url":"https://h/p","n":1}'), '{"url":"https://h/p","n":1}');
  assert.equal(stripUrlsInText("mailto:x@y.z plain text 10:33"), "mailto:x@y.z plain text 10:33");
  assert.equal(stripUrlsInText("/home/u/file.txt and a/b?c and here?x=1"), "/home/u/file.txt and a/b?c and here?x=1");
  assert.equal(stripUrlsInText("two: http://a/1?x http://b/2?y"), "two: http://a/1 http://b/2");
  assert.equal(stripUrlsInText("no url here"), "no url here");
});

test("linear: a 40,000-character line of any shape is reduced in under 50 ms", () => {
  const N = 40000;
  const shapes = {
    dots: "http://h/a" + ".".repeat(N),
    "query dots": "http://h/a?" + ".".repeat(N),
    "digits and colons": "http://h/a?" + ":1".repeat(N / 2),
    "schemes": "http://".repeat(N / 7),
    "open brackets": "http://[".repeat(N / 8),
    "ipv6-like": "http://[" + ":".repeat(N),
    "at signs": "http://" + "@".repeat(N),
    "spaces and urls": "x http://h/?q ".repeat(N / 14),
    "slashes": "/".repeat(N),
    "parens then slashes": "(".repeat(N / 2) + "/".repeat(N / 2),
    "relative queries": " /?".repeat(N / 3),
    "at slash": "@/".repeat(N / 2),
  };
  stripUrlsInText(shapes.dots);   // warm up
  for (const [name, text] of Object.entries(shapes)) {
    const t0 = performance.now();
    stripUrlsInText(text);
    const ms = performance.now() - t0;
    assert.ok(ms < 50, name + ": " + ms.toFixed(1) + " ms");
  }
});
