# simplex_mind capture (Chrome extension)

Captures the last 30 s of an opted-in page's console and requests and posts them to a dashboard
capture, so an issue made from a screenshot carries what the app was doing (rulings R-D35 to R-D37,
memory #403). Chrome and Chromium only (Manifest V3, Chrome 121 or later); Firefox is not supported.

## Load it

1. Open `chrome://extensions` and switch on **Developer mode** (top right).
2. **Load unpacked** and choose this `extension/` folder.
3. Pin it from the puzzle-piece menu if you want its popup one click away.

After pulling a change to these files, press the reload arrow on the extension's card.

## Link it to the dashboard

1. Start the dashboard. It prints its start URL: `http://127.0.0.1:4317/#token=...`.
2. Open the extension's **Options** (from its popup, or Details > Extension options).
3. Paste the whole URL, **Save**, then **Test link**. `OK: ... answered with N captures` means it is
   linked. `refused the token (401)` means the token is stale: paste the URL the dashboard printed at
   its last start (`--new-token` rotates it).

Only a dashboard on this machine is taken (`http://127.0.0.1` or `http://localhost`, any port, or
none for port 80). The
token is kept in the extension's own storage (`chrome.storage.local`, set so that the extension's
content scripts in your app's pages cannot read or write it) and is sent only to that address: the
extension checks the stored address again before every request and refuses anything else, and the
popup shows the refusal.

## Opt in an origin

Nothing is captured until you opt in. On a page of your app, open the popup and tick **Capture this
origin**. Chrome asks for access to that origin (pages on 127.0.0.1 and localhost are allowed
already and do not ask). From then on, every page of that exact origin (scheme, host and port) is
captured, including pages already open. A page opened before the opt-in loses only the lines it logged
before. Untick it to stop; pages already loaded keep the console hook until they are reloaded,
but nothing from them is buffered or sent.

The popup shows the origin, whether the dashboard is linked, how many console lines and requests are
buffered for this tab, and the result of the last send.

## Sending

- **On its own:** while a tab of an opted-in origin is open, the extension looks at the dashboard's
  captures every 2 s. A new capture whose time is no more than 5 s before its previous look (a
  screenshot the dashboard's folder watcher just imported, or a paste) gets the last 30 s of the
  active opted-in tab, once.
- **Hotkey:** `Ctrl+Shift+Y` (`Command+Shift+Y` on a Mac) sends the last 30 s to the newest capture,
  whenever you like. Change it at `chrome://extensions/shortcuts`. The badge shows `OK` or `ERR`
  for a few seconds.
- **Popup:** **Send to newest capture** does the same as the hotkey.

The active opted-in tab is the active tab of the Chrome window used last, when it is opted in;
otherwise the opted-in tab used most recently.

## What it captures, and what it strips

| What | From | Kept |
|---|---|---|
| Console | `console.error`, `warn`, `log`, `info`; uncaught errors; unhandled promise rejections (a script in the page's own world) | the last 30 s, at most 200 lines, each cut to 2,000 characters |
| Requests | `chrome.webRequest`: the tab's requests that ended in the last 30 s | method, URL, status (0 = failed), duration in ms |
| Page | the tab | its origin and URL |

Every URL (each request's and the page's) is cut to scheme, host, port and path: **no query string,
no fragment, no user name or password**. The same goes for every http, https, ws, wss, file and
chrome-extension URL inside a console line, stack frames included, and for every relative one (`/`,
`./`, `../` or `//` where a reference can start: after white space, a bracket, a quote, `=`, `,`, `:`,
`@`, `<` or at the start of the line), the same rule as the dashboard's own. There a URL runs from
its scheme, or its first `.` or `/`, to the next white space, whatever it holds (parentheses,
brackets, braces, quotes, backslashes); its user name and password are removed, and so is everything
from the first `?` or `#` after its host (in a relative one without a host, the first anywhere),
except a stack frame's trailing `:line:col`:
`at http://localhost:5173/app.js?v=3:10:33` is sent as `at http://localhost:5173/app.js:10:33`,
`see https://en.wikipedia.org/wiki/Foo_(bar)?token=x now` as `see https://en.wikipedia.org/wiki/Foo_(bar) now`,
and `fetch failed: /api/session?token=x 500` as `fetch failed: /api/session 500`.
In a logged object each string and key has its URLs reduced as the object is written out, and the
parts are written with `", "` and `": "`, so the rest of the object survives:
`console.log([{url: "https://h/a?x=1", status: 500}])` is sent as `[{"url": "https://h/a", "status": 500}]`.
A plain string logged as text gets the white-space rule only: `{"url":"https://h/p?sig=s","n":1}`
logged as a string is sent as `{"url":"https://h/p`. URLs are reduced first, then the line is cut to
2,000 characters. All of this happens in the extension, before anything leaves the browser. The rest
of a console line is sent as the page logged it: a secret logged as plain text (not in a URL) is
only capped. Nothing is sent anywhere but the linked dashboard.

## Limits

- The console is the current page's: a navigation or reload starts it again. Requests are kept per
  tab across navigations.
- A request to another origin is seen only when the extension may access that origin too (127.0.0.1
  and localhost always; others only when opted in). A request still open when you send is not listed.
- Chrome may stop the extension's background worker (a browser or extension restart). It starts
  again within 30 s, or at the next tab event; a capture that lands in that gap is not sent on its
  own. Use the hotkey.
- The page's own scripts can see and imitate the messages the console hook exchanges. It is your
  own app under test; what it hands over is capped as it arrives (200 lines of 8,000 characters, one
  reply per request, no more than 20 tagged messages per request) and checked again before sending.
- A logged object is written out to 4 levels and 50 keys or items per level. It does not call the
  object's `toJSON`, and reads properties through their descriptors, so a property's getter is not
  called (it shows as `[getter]`). Not everything is avoided: naming an object reads its
  `Symbol.toStringTag`, which a class may define as a getter, and a Proxy's traps run; whatever
  throws is caught and the page's own console call still runs. A plain object with a very large
  number of keys still costs the browser one listing of its keys on each log.

## Tests

```bash
cd extension && node --test
```

Plain Node (v22) test runner, no dependencies: the ring buffers, URL stripping, the capture
matching rule, the start-URL parser, the POST body, the console hook and relay in a `vm` context,
and the manifest.
