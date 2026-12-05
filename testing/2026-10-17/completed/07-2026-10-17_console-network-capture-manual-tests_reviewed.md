# Console and network capture: the extension, end to end, manual tests (DASH-D1-011)

This walks the browser extension and the dashboard's Captured context from your side:
- you load the extension into Chrome and link it to the dashboard;
- a small test page of your own logs errors and makes requests with secrets in their addresses;
- you opt that page in, and a screenshot gets the page's last 30 seconds attached on its own;
- the hotkey attaches them to the newest screenshot;
- the Issues editor shows the captured console and requests, and the packet carries them;
- no secret from the test page is stored or shown anywhere;
- opting out stops it, and the end removes everything again.

Run it in the dashboard's checklist runner and press Send back, or mark this file by hand and send it
back as `07-2026-10-17_console-network-capture-manual-tests_reviewed.md`. DASH-D1-011 closes only on
your marks.

**Verified against:** 3e002103f7c35958be188aab246837c2b7759aa5
**Corrected:** re-stamped against 3e00210 after the side menu that slides away and themed scrollbars (DASH-D1-054, 055), the Checklists list opening on All and reflowing (DASH-D1-056, 061), the Issues page's Save, required stars, Area hint, drop to attach and narrow list (DASH-D1-057..060), and lists keeping their scroll when they remount (router.tsx). C1, D1, E1, E2, F2 and G2 point at Evidence boxes instead of the old blanks.
**Corrected:** re-stamped against 3f484d2, the Evidence box on every step (DASH-D1-004, your decision of 2026-10-17): every value a step asks you to note now goes in that step's `EVIDENCE` box, which every step has, marked or not; the `____` blanks and `+ ADD EVIDENCE` clicks are gone. No step was added or renumbered.
**Corrected:** re-stamped against db7a099; every step still matches the code. Known limits no longer says relative addresses are cleaned only by the dashboard: since 2671620 the extension reduces them with the same rule as the server before anything leaves the browser. Covers adds web/src/captures (the CONTEXT and NEW badges, the delete dialog). P1 asks for db7a099.
**Covers:** extension, server/captures.py, server/routes/captures.py, web/src/issues, web/src/captures
**Branch under test:** develop of `~/projects/<user>_dashboard`. This check is only valid on a
checkout that carries that code; another branch runs different code.

**Never paste your dashboard token into this checklist.** Step A4 has you copy the dashboard's start
URL, which ends in `#token=` and the token. That token is the key to your dashboard. Paste it only
into the extension's options field. Evidence you send back is kept in the repository.

**What this changes. Read this before you start.**
- **The extension is installed into your Chrome** until G5 removes it.
- **One real bug ticket.** E1 creates it in `<user>_dashboard`'s tickets, reported by you. G1 closes
  it as Won't fix.
- **Three screenshots** (C1, D1, F2). G2 moves all three to your desktop Trash. Use throwaway
  screenshots: the screen you capture does not matter.
- **A scratch folder** `~/capture-test` holds the test page until G6 removes it.
- **The Include in packet switch** of the E1 issue is kept in this browser's storage (it stays after
  the ticket is closed, and does nothing).

Nothing else is written.

**Three tabs, one Chrome window.**
- **Tab 1:** this checklist in the runner. Mark every step there.
- **Tab 2:** the dashboard's Captures and Issues screens (P4).
- **Tab 3:** the test page (B3). Keep it in the same Chrome window as tabs 1 and 2.
- "The address" means that tab's address bar; Chrome may hide the `http://` part.
- The dashboard shows labels, buttons, chips and badges in capitals. The Pass lines quote them as you
  see them. The extension's popup shows its field labels in capitals too.

**Why one terminal stays busy.** B2 starts the test page's server in its own terminal. Leave it
running until G6. Run the other commands in a second terminal.

**Note these as you go.** Several steps ask for a name or an id from an earlier step. Type each
one in the Evidence box of the step named beside it, and look it up there when a later step asks:

- C1 screenshot name: in C1's Evidence box
- D1 screenshot name: in D1's Evidence box
- F2 screenshot name: in F2's Evidence box
- The issue's id: in E1's Evidence box

## Prerequisites

The dashboard has no venv of its own; nothing has to be activated. The repository has no remote,
so there is nothing to pull. You need Google Chrome (or Chromium): the extension does not run in
Firefox.

- [x] **P1. The dashboard folder is on develop at the tested commit or later.**
      ```
      cd /home/<user>/projects/<user>_dashboard && git branch --show-current && git log -1 --format=%h
      ```
      Pass: the first line is `develop`, the second `3e00210` or a later commit.
      Fail: another branch name, or an older commit. Paste both lines.

      **Seen:**
      ```
      [agent] PASS: read-only on your checkout:
      $ cd /home/<user>/projects/<user>_dashboard && git branch --show-current && git log -1 --format=%h
      develop
      f572335
      (f572335 is later than db7a099: merge-base --is-ancestor says yes.) The sandbox copy is also develop at f572335.
      ```
- [x] **P2. The dashboard is restarted, so its server and pages are the new build.** In the terminal
      where `<user>-dashboard` runs, press Ctrl-C, then start it again:
      ```
      <user>-dashboard
      ```
      Pass: possibly `<user>-dashboard: building the web app` first, then a line starting
      `<user>_dashboard: http://127.0.0.1:4317/#token=`, then
      `<user>-dashboard: running on http://127.0.0.1:4317, press Ctrl-C to stop`, and Chrome opens
      the dashboard. Do not paste the `#token=` line here.
      <!-- src: bin/<user>-dashboard say "building the web app"; say "running on $BASE, press Ctrl-C to stop"; server/__main__.py start_line "<user>_dashboard: " + auth.start_url -->
      Fail: `<user>-dashboard: already running on http://127.0.0.1:4317, opening the browser`
      (the old server is still up: stop it in its own terminal first), or an error. Paste the output
      without the token.

      **Seen:**
      ```
      [agent] For you: restarting your own server is yours. The sandbox server (port 4402, a fresh `npm run build` of f572335) printed `<user>_dashboard: http://127.0.0.1:4402/#token=...` as its first line.
      ```
- [x] **P3. Tab 1: this checklist in the runner.** If this checklist is not already open, paste this
      into the address bar and press Enter:
      ```
      http://127.0.0.1:4317/checklists/<user>_dashboard/2026-10-17/07-2026-10-17_console-network-capture-manual-tests.md
      ```
      Pass: this checklist, with the toolbar `N OF 39 MARKED`, `SAVED`, `OPEN .MD`,
      `PREVIEW REVIEWED.MD`, `DOWNLOAD`, `SEND BACK`.
      <!-- src: web/src/checklist/view.tsx RunnerToolbar; markCounts total = the steps of this file -->
      Fail: an error line in place of the checklist. Paste it.

      **Seen:**
      ```
      [agent] PASS: Chrome for Testing 149 headless 1440x900, sandbox port 4402: toolbar `0 OF 39 MARKED | 0 / 39 | SAVED | OPEN .MD | PREVIEW REVIEWED.MD | DOWNLOAD | SEND BACK`.
      ```
- [x] **P4. Tab 2: Captures is watching your screenshots folder.** Open a new tab, paste this and
      press Enter:
      ```
      http://127.0.0.1:4317/review/captures
      ```
      Pass: the dashed banner has a green badge `WATCHING` and the folder your screenshot tool saves
      to (on GNOME, `~/Pictures/Screenshots`).
      <!-- src: web/src/captures/CapturesScreen.tsx WatchBadge ("Watching " + watch_folder_display) -->
      Fail: `FOLDER MISSING · …`, or another folder. Set the folder as in checklist 06, step A1, then
      tick this step. Paste what the badge read.

      **Seen:**
      ```
      [agent] For you: your own watched folder is yours to check. The sandbox's Captures page showed the green badge `WATCHING /tmp/.../sb/sb2/shots` (its own folder).
      ```

---

## A. Load the extension and link it (tab 2, then a Chrome page)

- [x] **A1. Load it unpacked.**
      1. In a new tab, open `chrome://extensions` (type it into the address bar).
      2. Switch on **Developer mode** (top right).
      3. Press **Load unpacked** and choose the folder `/home/<user>/projects/<user>_dashboard/extension`.

      Pass: a card `<user>_mind capture` with `0.1.0`, the description
      `Sends the last 30 s of an opted-in page's console and requests to a <user>_mind dashboard capture.`,
      its switch on, and no red `Errors` button.
      <!-- src: extension/manifest.json name, version, description -->
      Fail: a red `Errors` button, or a `Failed to load extension` box. Paste its text.
      > Expected, do not report: the card's ID is 32 letters and differs on every machine; Chrome
      > derives it from the folder.

      **Seen:**
      ```
      [agent] PASS: Chrome for Testing 149 headless, sandbox copy of extension/ (diff -r: identical to yours), loaded with --load-extension instead of the Load unpacked button. chrome://extensions after switching Developer mode on: name `<user>_mind capture`, version `0.1.0`, description `Sends the last 30 s of an opted-in page's console and requests to a <user>_mind dashboard capture.`, enable toggle aria-pressed=true, no #errors-button. Screenshot: /home/<user>/projects/<user>_dashboard/.work/DASH-D1-068/evidence/07-2026-10-17_console-network-capture-manual-tests/A1.png. Also: `node --test` in extension/: `# tests 55 # pass 55 # fail 0`.
      ```
- [x] **A2. The popup, before it is linked.** Click the puzzle-piece icon in Chrome's toolbar, then
      the pin beside `<user>_mind capture`, so its icon stays in the toolbar. Go to tab 2 and click
      that icon.
      Pass: a small window titled `<user>_mind capture` with:
      - `ORIGIN` `http://127.0.0.1:4317` and an unticked box `Capture this origin`;
      - `DASHBOARD` `not linked: paste the start URL in the options` in red;
      - `BUFFERED, LAST 30 S` `not captured: this origin is not opted in`;
      - a greyed `SEND TO NEWEST CAPTURE` button, and an `Options` link.
      <!-- src: extension/popup.html labels; extension/popup.js refresh() (not linked, not captured, send disabled while !linked) -->
      Fail: anything else. Paste the popup's lines.
      > Do not tick `Capture this origin` here: this tab is the dashboard itself.

      **Seen:**
      ```
      [agent] PASS: popup opened with chrome.action.openPopup() on the dashboard tab (pinning and the toolbar click are yours). ORIGIN `http://127.0.0.1:4402`, Capture this origin unticked; DASHBOARD `not linked: paste the start URL in the options` (class bad, red); BUFFERED, LAST 30 S `not captured: this origin is not opted in`; SEND TO NEWEST CAPTURE disabled; Options link present.
      ```
- [x] **A3. Options refuses an address that is not your dashboard.** Click `Options` in the popup. A
      tab `<user>_mind capture - options` opens. Paste this into `DASHBOARD START URL` and press `SAVE`:
      ```
      http://example.com/#token=x
      ```
      Pass: the line under the buttons reads
      `the dashboard runs on http://127.0.0.1 or http://localhost; this URL is http://example.com` in
      red, and `LINKED TO` still reads `not linked`.
      <!-- src: extension/lib/link.js parseStartUrl (BadStartUrl "the dashboard runs on ..."); extension/options.js show() -->
      Fail: `Saved.`, or no line. Paste the line.

      **Seen:**
      ```
      [agent] PASS: Options link opened tab `<user>_mind capture - options`. Saved `http://example.com/#token=x`: line `the dashboard runs on http://127.0.0.1 or http://localhost; this URL is http://example.com` (class bad), LINKED TO `not linked`.
      ```
- [x] **A4. Save your dashboard's start URL.** Find the line the dashboard printed at P2, starting
      `<user>_dashboard: http://127.0.0.1:4317/#token=`, and copy the address part (from `http` to
      the end). If it has scrolled away, this prints it again in your terminal:
      ```
      echo "http://127.0.0.1:4317/#token=$(cat /home/<user>/projects/<user>_dashboard/data/token)"
      ```
      Paste the address into `DASHBOARD START URL` (it shows as dots) and press `SAVE`.
      Pass: `Saved. Test link checks the token.` in green, the field empties, and `LINKED TO` reads
      `http://127.0.0.1:4317`.
      <!-- src: extension/options.js save handler ("Saved. Test link checks the token."), show() -->
      Fail: a red line. Paste it. **Do not paste the address or the token here.**

      **Seen:**
      ```
      [agent] PASS: pasted the sandbox start URL (port 4402, its own token; field type=password), SAVE: `Saved. Test link checks the token.` (class ok), field empty afterwards, LINKED TO `http://127.0.0.1:4402`.
      ```
- [x] **A5. Test link.** Press `TEST LINK`.
      Pass: `OK: http://127.0.0.1:4317 answered with N captures` in green, N the number of cards on
      the Captures page.
      <!-- src: extension/options.js test handler ("OK: " + base + " answered with " + n + " captures") -->
      Fail: `the dashboard refused the token (401): paste the URL it printed at its last start` (you
      pasted an older token: repeat A4), or `cannot reach http://127.0.0.1:4317: is the dashboard running?`.
      Paste the line.

      **Seen:**
      ```
      [agent] PASS: TEST LINK: `OK: http://127.0.0.1:4402 answered with 11 captures` (class ok); the sandbox Captures page held 11 cards at that moment.
      ```
- [x] **A6. The hotkey is registered.** Open `chrome://extensions/shortcuts` in this tab.
      Pass: under `<user>_mind capture`, `Send the last 30 s to the newest capture` with `Ctrl + Shift + Y`.
      <!-- src: extension/manifest.json commands "send-to-newest" (suggested_key Ctrl+Shift+Y, description) -->
      Fail: the field is empty (another extension took the keys). Click its pencil, press
      Ctrl+Shift+Y, and write here which keys you set; use those keys in D2. Then tick this step.
      Close this tab and the options tab.

      **Seen:**
      ```
      [agent] PASS: chrome://extensions/shortcuts in the same Chrome: under `<user>_mind capture`, `Send the last 30 s to the newest capture` with the shortcut field `Ctrl + Shift + Y` (chrome.commands.getAll agrees: send-to-newest `Ctrl+Shift+Y`). On your Chrome another extension could hold the keys; this profile had none. Screenshot: /home/<user>/projects/<user>_dashboard/.work/DASH-D1-068/evidence/07-2026-10-17_console-network-capture-manual-tests/A6.png
      ```

## B. The test page and the opt-in (two terminals, then tab 3)

- [x] **B1. Write the test page.** In your second terminal:
      ```
      mkdir -p ~/capture-test && printf '%s\n' \
        '<!doctype html>' \
        '<html lang="en">' \
        '<head><meta charset="utf-8"><title>CL07 capture test page</title></head>' \
        '<body>' \
        '<h1>CL07 capture test page</h1>' \
        '<p>Press Make noise, then take a screenshot within 30 seconds.</p>' \
        '<button id="noise">Make noise</button>' \
        '<script>' \
        'function noise() {' \
        '  console.log("cl07 log line");' \
        '  console.warn("cl07 warning: slow response from http://127.0.0.1:8765/api/slow?token=SECRET_WARN");' \
        '  console.error("cl07 error: GET http://127.0.0.1:8765/api/items?filter[owner]=me&token=SECRET_ERR failed");' \
        '  console.log({ url: "http://127.0.0.1:8765/api/x?token=SECRET_OBJ", status: 500 });' \
        '  fetch("/api/missing?token=SECRET_FETCH");' \
        '  fetch("/index.html?token=SECRET_OK");' \
        '  setTimeout(() => { throw new Error("cl07 thrown on purpose"); }, 0);' \
        '}' \
        'document.getElementById("noise").addEventListener("click", noise);' \
        '</script>' \
        '</body>' \
        '</html>' \
        > ~/capture-test/index.html && grep -c SECRET ~/capture-test/index.html
      ```
      Pass: `5`.
      Fail: another number, or a `bash:` error. Paste the output.
      > What the page does on each click of Make noise: a log line, a warning and an error, each with
      > an address carrying `token=SECRET_…`; a logged object holding such an address; a request that
      > answers 404 and one that answers 200, both with `?token=SECRET_…`; and an uncaught error.
      > The line and column in later steps (`:16:28`) are the `throw` in this page, so paste the
      > block exactly as it is.

      **Seen:**
      ```
      [agent] PASS: the step's printf block run with ~ as the sandbox home ($SB/home/<user>/index.html):
      5
      ```
- [x] **B2. Serve it on port 8765.** In your first terminal (it stays busy until G6):
      ```
      cd ~/capture-test && python3 -m http.server 8765 --bind 127.0.0.1
      ```
      Pass: `Serving HTTP on 127.0.0.1 port 8765 (http://127.0.0.1:8765/) ...`
      <!-- src: Python 3.12 http.server.test() print "Serving HTTP on {host} port {port} (http://{url_host}:{port}/) ..." -->
      Fail: `OSError: [Errno 98] Address already in use`. Something else uses port 8765: stop it, or
      write the port you used instead here and use it in every address below. Paste the line.

      **Seen:**
      ```
      [agent] PASS: `cd $SB/home/<user> && python3 -m http.server 8765 --bind 127.0.0.1` (in the background, log to a file):
      Serving HTTP on 127.0.0.1 port 8765 (http://127.0.0.1:8765/) ...
      ```
- [x] **B3. Tab 3: open the test page, with a secret in its own address.** Open a new tab in the same
      window, paste this and press Enter:
      ```
      http://127.0.0.1:8765/?session=SECRET_PAGE#frag
      ```
      Pass: the heading `CL07 capture test page` and a `Make noise` button. The B2 terminal prints a
      line ending `"GET /?session=SECRET_PAGE HTTP/1.1" 200 -`.
      Fail: `This site can't be reached` (B2 is not running). Paste the terminal's last line.
      > Expected, do not report: the B2 terminal prints every request with its full address,
      > secrets included, and a `404` for `/favicon.ico`. That is the test page's own server
      > talking to you. It is not the dashboard, and nothing of it is sent anywhere.

      **Seen:**
      ```
      [agent] PASS: tab opened at http://127.0.0.1:8765/?session=SECRET_PAGE#frag: heading `CL07 capture test page`, button `Make noise`. Server log:
      "GET /?session=SECRET_PAGE HTTP/1.1" 200 -
      code 404, message File not found
      "GET /favicon.ico HTTP/1.1" 404 -
      ```
- [x] **B4. The popup on the test page, before the opt-in.** With tab 3 in front, click the
      extension's icon.
      Pass:
      - `ORIGIN` `http://127.0.0.1:8765` and `Capture this origin` unticked;
      - `DASHBOARD` `http://127.0.0.1:4317 - linked, N captures` in green;
      - `BUFFERED, LAST 30 S` `not captured: this origin is not opted in`;
      - `SEND TO NEWEST CAPTURE` can be pressed (do not press it).
      <!-- src: extension/popup.js refresh() (state.base + " - linked, " + captures + " captures"; not opted in) -->
      Fail: `not linked`, or a red line after the address. Paste the popup's lines.

      **Seen:**
      ```
      [agent] PASS: popup on the test page tab: ORIGIN `http://127.0.0.1:8765`, box unticked; DASHBOARD `http://127.0.0.1:4402 - linked, 11 captures` (class ok, green); BUFFERED `not captured: this origin is not opted in`; SEND TO NEWEST CAPTURE enabled.
      ```
- [x] **B5. Opt in, then make noise.**
      1. In the popup, tick `Capture this origin`.
      2. Click on tab 3's page (the popup closes) and press `Make noise` once.
      3. Within 30 seconds, click the extension's icon again.

      Pass:
      - After step 1, with no Chrome permission prompt: the box stays ticked and
        `BUFFERED, LAST 30 S` reads `0 console lines, 0 requests`.
      - After step 3: `5 console lines, 2 requests`.
      <!-- src: extension/popup.js opt change handler (permissions.request, then opt-in), refresh() counts; extension/background.js optIn (registers and injects into open tabs), status(); manifest host_permissions http://127.0.0.1/* -->
      Fail: the box unticks itself, `permission for http://127.0.0.1:8765 was not given`, or the
      counts stay `0 console lines, 0 requests` after Make noise. Paste the popup's lines.
      > Expected, do not report: no prompt. 127.0.0.1 and localhost are allowed when the extension
      > is installed (it needs them to reach the dashboard). Opting in still decides what is captured.
      > Expected, do not report: two clicks within 30 seconds read `10 console lines, 4 requests`.

      **Seen:**
      ```
      [agent] PASS: ticked Capture this origin with a real (CDP input) click in the popup: box stayed ticked, BUFFERED `0 console lines, 0 requests`, no failure line (a refused permission would have unticked it with `permission for ... was not given`; headless cannot show whether a prompt would appear, but the request resolved granted). After Make noise once and reopening the popup: `5 console lines, 2 requests`.
      ```
- [x] **B6. Optional: opt in a site on the internet.** Skip this if you like: mark it Pass and write
      `skipped` under Evidence. The reviewer could not check whether Chrome's permission prompt
      closes the popup before the opt-in is recorded. That is what this step finds out.
      1. In tab 3, open `https://example.com` and click the extension's icon.
      2. Tick `Capture this origin`. Chrome asks: `<user>_mind capture` wants to read and change
         your data on `example.com`. Press `Allow`.
      3. Click the extension's icon again.
      4. Untick `Capture this origin`, then go back to the test page in tab 3 (Alt+Left).

      Pass: after step 3, `ORIGIN` reads `https://example.com`, the box is ticked, and
      `BUFFERED, LAST 30 S` reads `0 console lines, 0 requests` (or more). After step 4 the box is
      unticked.
      <!-- src: extension/popup.js opt change handler (permissions.request in the click, then sendMessage opt-in); extension/manifest.json optional_host_permissions <all_urls> -->
      Fail: after step 3 the box is unticked, though you pressed Allow. Write that down: the prompt
      closed the popup before the opt-in was recorded. Tick it again: it then sticks without a
      prompt. Untick it as in step 4.

      **Seen:**
      ```
      [agent] For you: this step is about Chrome's permission prompt for example.com closing the popup, which a headless run cannot click or watch.
      skipped
      ```

## C. A screenshot gets the page's last 30 seconds on its own (tab 3, then tab 2)

- [x] **C1. Make noise, then take a screenshot.** If you pressed Make noise in B5 less than 30
      seconds ago, wait until 30 seconds have passed: the counts below assume one click.
      1. Look at tab 2's Captures page and note the newest card.
      2. Go to tab 3 and press `Make noise` once.
      3. Within 30 seconds, with tab 3 still in front, press PrtSc and save a screenshot of
         anything. On GNOME the screenshot tool opens: press Enter or click its round button.
      4. Go to tab 2.

      Type the new card's name in this step's Evidence box.
      Pass: within about 10 seconds, a toast `Screenshot from … captured`, and a new card at the top
      with a blue `CONTEXT` badge and a `NEW` badge. Resting the mouse on `CONTEXT` shows
      `Console and network captured with this screenshot`.
      <!-- src: web/src/captures/CapturesScreen.tsx CaptureCard (Badge "Context", title); server/routes/captures.py list_captures has_context; extension/lib/match.js capturesToSend (5 s back from the previous look); extension/background.js look() every POLL_MS -->
      Fail: the card has `NEW` but no `CONTEXT` after 20 seconds. Open the popup on tab 3 and paste
      its `DASHBOARD` line and the line under `SEND TO NEWEST CAPTURE`.
      > Expected, do not report: before the screenshot no card has `CONTEXT`. The badge also needs
      > the Captures page's next refresh (every 5 seconds).

      **Seen:**
      ```
      [agent] PASS, with one stand-in: instead of PrtSc, a fresh PNG named `Screenshot from 2026-10-18 17-47-50.png` was moved into the sandbox's watched folder 1.5 s after Make noise (30 s after the B5 click), test page in front. Tab 2 then had toast `Screenshot from 2026-10-18 17-47-50.png captured`, and the top card `Screenshot from 2026-10-18 17-47-50.png | CONTEXT | NEW | Unassigned`; the CONTEXT badge's title `Console and network captured with this screenshot`. Before: newest card was `Screenshot from 2026-10-17 22-27-03 (copy).png`, no CONTEXT. Screenshot: /home/<user>/projects/<user>_dashboard/.work/DASH-D1-068/evidence/07-2026-10-17_console-network-capture-manual-tests/C1.png
      ```
- [x] **C2. The popup says what it sent.** Go to tab 3 and click the extension's icon.
      Pass: under `SEND TO NEWEST CAPTURE`, a green line
      `Sent to c…: 5 console lines, 2 requests (N s ago)`, where `c…` is 13 characters.
      <!-- src: extension/popup.js showSend ("Sent to " + capture + ": " + console + " console lines, " + network + " requests"), refresh() (" (" + ago + ")"); server/captures.py ID_RE c[0-9a-f]{12} -->
      Fail: a red line. Paste it.

      **Seen:**
      ```
      [agent] PASS: popup on the test page: `Sent to c738510db3836: 5 console lines, 2 requests (13 s ago)` (class ok); the id has 13 characters.
      ```
- [x] **C3. The stored file has the console and no secret.** In your second terminal:
      ```
      cd /home/<user>/projects/<user>_dashboard && F=$(ls -t data/captures/*.context.json | head -1) && echo "$F" && grep -c cl07 "$F" && grep -c -E 'SECRET|token=|\?' "$F"
      ```
      Pass: three lines: `data/captures/c….context.json` (the C2 id), then `1`, then `0`.
      <!-- src: server/captures.py set_context (one JSON line, <id>.context.json), clean_context (strip_url, strip_text_urls) -->
      Fail: `ls: cannot access` (no context was stored), the second line `0`, or the third line not
      `0`. Paste the output.
      > Why these three: the first names the newest context file, the second proves it is this
      > page's (it holds `cl07`), and the third counts lines holding `SECRET`, `token=` or a `?`.

      **Seen:**
      ```
      [agent] PASS: run in the sandbox dash folder:
      $ cd $DS && F=$(ls -t data/captures/*.context.json | head -1) && echo "$F" && grep -c cl07 "$F" && grep -c -E 'SECRET|token=|\?' "$F"
      data/captures/c738510db3836.context.json
      1
      0
      ```

## D. The hotkey (tab 3, then tab 2)

- [x] **D1. A screenshot while no opted-in page is open gets nothing.** Close tab 3. Press PrtSc and
      save a screenshot. Go to tab 2.
      Type the new card's name in this step's Evidence box.
      Pass: a toast `Screenshot from … captured` and a new card with `NEW` and no `CONTEXT`, and it
      still has no `CONTEXT` 20 seconds later.
      <!-- src: extension/background.js look() (no opted-in tab: the watch stops) -->
      Fail: the card gets `CONTEXT`. Say whether another tab of `http://127.0.0.1:8765` was open.

      **Seen:**
      ```
      [agent] PASS, PrtSc stood in for by a fresh PNG `Screenshot from 2026-10-18 17-48-48.png` moved into the watched folder after a browser restart with no 8765 tab open (tabs: the runner and Captures only). The card shows `NEW` and no CONTEXT 8 s later and still none 29 s later. The `Screenshot from ... captured` toast was not recorded this time: my toast recorder started with the page load, and the card was already there at the first look; the C1 run did see that toast.
      ```
- [x] **D2. Ctrl+Shift+Y sends to the newest screenshot.** Wait until 30 seconds have passed since
      the D1 screenshot. Then:
      1. Open the test page again in a new tab (this is tab 3 from now on):
         ```
         http://127.0.0.1:8765/?session=SECRET_PAGE#frag
         ```
      2. Press `Make noise` once.
      3. With tab 3 in front, press Ctrl+Shift+Y (or the keys you set in A6).
      4. Go to tab 2.

      Pass: the extension's icon shows a green `OK` badge for about 4 seconds, and within about 5
      seconds the D1 card has a `CONTEXT` badge.
      <!-- src: extension/background.js commands.onCommand -> sendNewest (the first capture of GET /api/captures, newest first), badge(ok) "OK" for 4000 ms -->
      Fail: a red `ERR` badge (click the icon and paste the line under `SEND TO NEWEST CAPTURE`), or
      no badge at all (the hotkey did not reach Chrome: say which keys you pressed).
      > Expected, do not report: the opt-in from B5 still holds after the tab was closed. The
      > reopened page is captured from its first line.

      **Seen:**
      ```
      [agent] For you: the hotkey cannot be pressed from a headless run (Playwright's Ctrl+Shift+Y reached the page, not Chrome: no badge, no CONTEXT). What sendNewest does was checked with the popup's SEND TO NEWEST CAPTURE on the reopened test page after Make noise: badge `OK`, gone again about 4 s later; popup `Sent to c9ed49065e99c: 5 console lines, 4 requests` (4 requests: the reopened page loaded plus the two fetches); the D1 card then had CONTEXT.
      ```
- [x] **D3. Two context files are this page's.**
      ```
      cd /home/<user>/projects/<user>_dashboard && grep -l cl07 data/captures/*.context.json | wc -l
      ```
      Pass: `2` (C1's and D1's).
      Fail: another number. Paste it.

      **Seen:**
      ```
      [agent] PASS: with D2's send made from the popup button instead of the hotkey (see D2):
      $ cd $DS && grep -l cl07 data/captures/*.context.json | wc -l
      2
      ```

## E. The Issues editor: the section, its chips, the packet (tab 2)

- [x] **E1. A throwaway issue.** In tab 2, paste this and press Enter:
      ```
      http://127.0.0.1:4317/review/issues?project=<user>_dashboard
      ```
      Click `NEW ISSUE`. In the form's project select (top right of the form) choose
      `<user>_dashboard`. Type the title `CL07 test issue: captured context`, choose Severity
      `minor`, type Area `CL07 test`, and press `SAVE`. Type the id from the form's label in
      this step's Evidence box.
      Pass: the form's label reads `DASH-D1-NNN · SIMPLEX_DASHBOARD`, the badge reads `SAVED`, and the
      address ends in `id=DASH-D1-NNN`.
      <!-- src: web/src/issues/IssueEditor.tsx NewIssueEditor ("Save creates a bug ticket in "), EditorHead issue.id + " · " + issue.project, SAVE_BADGE -->
      Fail: a red toast. Paste it.
      > Why not reuse checklist 06's issue: 06 closes both of its issues by its end (one Done, one
      > Won't fix), and choosing another screenshot clears an issue's pins, so reusing one would
      > change 06's evidence. To tell whether an open one exists, run
      > `cd ~/projects/<user>_mind && venv/bin/<user> ticket list --target <user>_dashboard --status open --query "CL06 test issue"`.
      > A row there means checklist 06 is still under way: leave its issue alone.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4402: NEW ISSUE, project <user>_dashboard, title `CL07 test issue: captured context`, Severity minor, Area `CL07 test`, save line `SAVE CREATES A BUG TICKET IN SIMPLEX_DASHBOARD`, SAVE. Label `DASH-D1-069 · SIMPLEX_DASHBOARD`, badge `SAVED`, address ends `id=DASH-D1-069`, no red toast. The ticket is in the sandbox's tickets.db only; your run makes its own id.
      ```
- [x] **E2. Attach the C1 screenshot: the Captured context section appears.** In the editor's
      `SCREENSHOT` select, choose the C1 screenshot (its name is in C1's Evidence box, ending ` · new`).
      Pass: under the screenshot:
      - a line `CAPTURED WITH SCREENSHOT · BROWSER EXTENSION` with a switch `Include in packet`,
        switched on;
      - `CONSOLE · 5` and a dark log of five rows, each a time `HH:MM:SS`, a kind (`LOG`, `WARN`,
        `ERROR`) and the text;
      - `NETWORK · 2` and a table of two rows: `GET`, `http://127.0.0.1:8765/index.html`, `200`,
        `…ms`; and `GET`, `http://127.0.0.1:8765/api/missing`, a red `404` badge, `…ms`.
      <!-- src: web/src/issues/CapturedContext.tsx CapturedContextSection (CONTEXT_HEAD, INCLUDE_LABEL), ListHead label + " · " + count, NetworkTable; web/src/issues/context.ts includeByDefault (on with an error or a failed request) -->
      Fail: `No console or network capture with this screenshot` in a dashed box, or other counts.
      Paste what the section shows.
      > Expected, do not report: the two network rows can come in either order. Both requests
      > start at the same moment.

      **Seen:**
      ```
      [agent] PASS: Screenshot select set to the C1 capture. Section: `CAPTURED WITH SCREENSHOT · BROWSER EXTENSION`, `Include in packet` switch on; `CONSOLE · 5` and five rows, each `17:47:49` + LOG/WARN/ERROR + text; `NETWORK · 2`: `GET http://127.0.0.1:8765/api/missing 404 2ms` and `GET http://127.0.0.1:8765/index.html 200 2ms`. (The option's label, read after the pick, was `Screenshot from 2026-10-18 17-47-50.png`: the ` · new` suffix drops once this issue holds the capture, as IssueEditor.tsx builds it. The red colour of the 404 badge is yours to see.) Screenshot: /home/<user>/projects/<user>_dashboard/.work/DASH-D1-068/evidence/07-2026-10-17_console-network-capture-manual-tests/E2.png
      ```
- [x] **E3. No secret in the section: every address is cut at its `?`.** Read the five console
      rows and the two network rows.
      Pass: the console texts are exactly:
      - `cl07 log line`
      - `cl07 warning: slow response from http://127.0.0.1:8765/api/slow`
      - `cl07 error: GET http://127.0.0.1:8765/api/items failed`
      - `{"url": "http://127.0.0.1:8765/api/x", "status": 500}`
      - `Uncaught Error: cl07 thrown on purpose`, and on its next line
        `at http://127.0.0.1:8765/:16:28`

      Nowhere in the section is there a `SECRET`, a `token=`, a `?`, a `session=` or a `#frag`.
      <!-- src: extension/lib/strip.js stripUrlsInText, reduceTextUrl (query to the next white space removed, :line:col kept); extension/page_hook.js quoted() (an object's strings reduced, ", " and ": " separators); server/captures.py strip_text_urls -->
      Fail: any of those shows. Paste the row.
      > Expected, do not report: `:16:28` is the line and column of the `throw` in the test page.
      > The page's own address lost `?session=SECRET_PAGE`, but a stack trace keeps its line and
      > column.

      **Seen:**
      ```
      [agent] PASS: console texts exactly: `cl07 log line`; `cl07 warning: slow response from http://127.0.0.1:8765/api/slow`; `cl07 error: GET http://127.0.0.1:8765/api/items failed`; `{"url": "http://127.0.0.1:8765/api/x", "status": 500}`; `Uncaught Error: cl07 thrown on purpose` then `    at http://127.0.0.1:8765/:16:28`. Counts in the section's text: SECRET 0, token= 0, ? 0, session= 0, #frag 0.
      ```
- [x] **E4. The console's Kind chips filter it, in the address.** Beside `CONSOLE · 5` are the chips
      `KIND` `+ ERROR · 2` `+ WARN · 1` `+ LOG · 2` `+ INFO · 0`. Click `+ ERROR · 2`. Then click
      the `×` on the chip it became.
      Pass:
      - After the first click, the chip reads `error · 2` with an `×`, the log shows only the two
        `ERROR` rows, and the address holds `ctx.kind=error`.
      - After the `×`, the five rows are back and `ctx.kind` is gone from the address.
      <!-- src: web/src/issues/CapturedContext.tsx CONSOLE_KIND_FILTER (prefixed "ctx."), ListHead FilterRow counts; web/src/screens/filters.tsx FilterRow ("+ " + label + " · " + count) -->
      Fail: the rows do not change, or the address does not change. Paste the address.

      **Seen:**
      ```
      [agent] PASS: chips `KIND | + ERROR · 2 | + WARN · 1 | + LOG · 2 | + INFO · 0`. After + ERROR: chip `error · 2` with ×, log shows only the two ERROR rows, address `...&ctx.kind=error`. After the ×: all five rows back, address `/review/issues?project=<user>_dashboard&id=DASH-D1-069`.
      ```
- [x] **E5. The console's order toggle.** Click `OLDEST FIRST` beside the console's chips. Then click
      it again.
      Pass:
      - After the first click, the button reads `NEWEST FIRST`, the top row is
        `ERROR` `Uncaught Error: cl07 thrown on purpose`, and the address holds `ctx.console.order=desc`.
      - After the second, it reads `OLDEST FIRST`, the top row is `LOG` `cl07 log line`, and
        `ctx.console.order` is gone from the address.
      <!-- src: web/src/issues/CapturedContext.tsx ORDER_TEXT, CONSOLE_ORDER_KEY; web/src/issues/context.ts orderConsole -->
      Fail: the order does not change. Paste the top row.
      > Expected, do not report: the first four lines are logged in the same millisecond or two,
      > so their order among themselves can differ between the two directions. Only the top row
      > is checked here.

      **Seen:**
      ```
      [agent] PASS: first click: button `NEWEST FIRST`, top row `ERROR Uncaught Error: cl07 thrown on purpose`, address `...&ctx.console.order=desc`. Second: `OLDEST FIRST`, top row `LOG cl07 log line`, ctx.console.order gone.
      ```
- [x] **E6. The network's Status chips and order.** Beside `NETWORK · 2`: click `+ FAILED · 1`, then
      the `×` on the chip it became. Then click the network's `OLDEST FIRST`, then click it again.
      Pass:
      - With `failed · 1` chosen, one row: `http://127.0.0.1:8765/api/missing` with the red `404`,
        and the address holds `ctx.status=failed`. After the `×`, both rows are back.
      - With `NEWEST FIRST`, the two rows swap places and the address holds `ctx.network.order=desc`.
        After the second click, they swap back and the key is gone.
      <!-- src: web/src/issues/CapturedContext.tsx NETWORK_STATUS_FILTER (failed: >= 400 or 0), NETWORK_ORDER_KEY; web/src/issues/context.ts orderNetwork -->
      Fail: the rows do not change. Paste the address.

      **Seen:**
      ```
      [agent] PASS: chips `STATUS | + FAILED · 1 | + OK · 1`. With `failed · 1`: one row `GET http://127.0.0.1:8765/api/missing 404 2ms`, address `...&ctx.status=failed`; after ×, both rows back. NEWEST FIRST: rows swapped (index.html first), address `...&ctx.network.order=desc`; second click swapped back, key gone.
      ```
- [x] **E7. The packet carries the errors and the failed request.** Scroll to `PACKET FOR CLAUDE CODE`
      (below the editor, or beside it on a wide window). Press `COPY`, then in tab 1 paste
      (Ctrl+V) into this step's `EVIDENCE` box.
      Pass: a toast `Packet copied`, and the dark text holds, after the
      `Severity: minor · Area: CL07 test` line:
      ```
      Console
        [HH:MM:SS] warn: cl07 warning: slow response from http://127.0.0.1:8765/api/slow
        [HH:MM:SS] error: cl07 error: GET http://127.0.0.1:8765/api/items failed
        [HH:MM:SS] error: Uncaught Error: cl07 thrown on purpose
              at http://127.0.0.1:8765/:16:28

      Failed requests
        GET http://127.0.0.1:8765/api/missing -> 404 (N ms)
      ```
      and then the `Screenshot:` line. The `LOG` lines and the `200` request are not in it, and
      neither is a `SECRET` or a `token=`.
      <!-- src: web/src/issues/packet.ts issuePacket (Console: errors and warnings oldest first, "  [time] kind: text", a further line indented by 4 more; Failed requests "  METHOD url -> status (N ms)"); web/src/issues/PacketCard.tsx PACKET_COPIED -->
      Fail: no `Console` or no `Failed requests` section. The pasted text is the evidence.

      **Seen:**
      ```
      [agent] PASS: COPY toasted `Packet copied`; clipboard text equals the shown packet. After `Severity: minor · Area: CL07 test`:
      Console
        [17:47:49] warn: cl07 warning: slow response from http://127.0.0.1:8765/api/slow
        [17:47:49] error: cl07 error: GET http://127.0.0.1:8765/api/items failed
        [17:47:49] error: Uncaught Error: cl07 thrown on purpose
              at http://127.0.0.1:8765/:16:28
      
      Failed requests
        GET http://127.0.0.1:8765/api/missing -> 404 (2 ms)
      
      Screenshot: <sandbox>/data/captures/c738510db3836.png
      No log lines, no 200 request, 0 SECRET or token=.
      ```
- [x] **E8. Include in packet off takes them out, and stays off after a reload.**
      1. Switch `Include in packet` off.
      2. Press F5 and wait for the issue to open again.
      3. Switch it back on.

      Pass:
      - After step 1, the packet has no `Console` and no `Failed requests` section.
      - After F5, the switch is still off and the packet still has neither.
      - After step 3, both sections are back.
      <!-- src: web/src/issues/CapturedContext.tsx useIncludeContext (writeInclude per issue); web/src/issues/context.ts INCLUDE_KEY localStorage -->
      Fail: the sections stay after step 1, or the switch is on again after F5. Say which.

      **Seen:**
      ```
      [agent] PASS: before: packet has Console and Failed requests. Switch off: switch unchecked, packet has neither. After reload: switch still off, packet still has neither. Switch on: both sections back.
      ```
- [x] **E9. The batch packet carries it too.** In tab 2, paste this and press Enter (the list holds
      only the E1 issue):
      ```
      http://127.0.0.1:4317/review/issues?project=<user>_dashboard&area=CL07%20test
      ```
      Click `SEND OPEN TO CLAUDE`. In the dialog press `COPY 1 IN THIS ORDER`, then in tab 1 paste
      into this step's `EVIDENCE` box.
      Pass:
      - The dialog `SEND OPEN ISSUES TO CLAUDE CODE` lists one row: `1.`, your E1 id, the title,
        `MINOR`.
      - A toast `Packet of 1 issue copied`.
      - The pasted text holds `Fix these in order. Finish and test each one before starting the next.`,
        then `## DASH-D1-NNN · CL07 test issue: captured context`, and the same `Console` and
        `Failed requests` sections as E7. No `SECRET` or `token=`.
      <!-- src: web/src/issues/BatchDialog.tsx BATCH_TITLE, "Copy " + n + " in this order", "Packet of 1 issue copied", useBatchContexts; web/src/issues/packet.ts BATCH_LINE, batchBody -->
      Fail: other rows in the dialog, `Copy` stays greyed under `Reading captured context…`, or the
      sections are missing. Paste what you see. Close the dialog with `CANCEL`.

      **Seen:**
      ```
      [agent] PASS: list `?project=<user>_dashboard&area=CL07%20test` held only DASH-D1-069. SEND OPEN TO CLAUDE: dialog `SEND OPEN ISSUES TO CLAUDE CODE`, one row `1. DASH-D1-069 CL07 test issue: captured context MINOR`; COPY 1 IN THIS ORDER enabled, toast `Packet of 1 issue copied`. Clipboard: `Fix these in order. Finish and test each one before starting the next.`, then `## DASH-D1-069 · CL07 test issue: captured context`, and the same Console and Failed requests lines as E7; 0 SECRET or token=.
      ```

## F. Opting out stops it (tab 3, then tab 2)

- [x] **F1. Opt out.** In tab 3, click the extension's icon and untick `Capture this origin`.
      Pass: `BUFFERED, LAST 30 S` reads `not captured: this origin is not opted in`.
      <!-- src: extension/popup.js refresh(); extension/background.js optOut (scripts unregistered, the tab's requests forgotten) -->
      Fail: the box ticks itself again. Paste the popup's lines.

      **Seen:**
      ```
      [agent] PASS: popup on the test page (box ticked, `0 console lines, 2 requests` after the browser restart and reload). Unticked: box unticked, BUFFERED `not captured: this origin is not opted in`; reopened popup: still unticked, same line.
      ```
- [x] **F2. A screenshot now gets nothing.** In tab 3 press `Make noise`, then within 30 seconds
      press PrtSc and save a screenshot. Go to tab 2's Captures page.
      Type the new card's name in this step's Evidence box.
      Pass: a new card with `NEW` and no `CONTEXT`, and still no `CONTEXT` 20 seconds later.
      <!-- src: extension/background.js look() (only opted-in origins' tabs are watched) -->
      Fail: the card gets `CONTEXT`. Paste the popup's lines on tab 3.
      > Expected, do not report: tab 3 still runs the console hook until it is reloaded, but nothing
      > of it is kept or sent.

      **Seen:**
      ```
      [agent] PASS, PrtSc stood in for by a fresh PNG `Screenshot from 2026-10-18 17-53-05.png` moved into the watched folder 1.5 s after Make noise on the opted-out page. Card `Screenshot from 2026-10-18 17-53-05.png | NEW | Unassigned`, no CONTEXT at 11 s, still none at 31 s. Popup on the test page: ORIGIN `http://127.0.0.1:8765`, box unticked, DASHBOARD `http://127.0.0.1:4402 - linked, 14 captures`, BUFFERED `not captured: this origin is not opted in`.
      ```

## G. Cleanup (tab 2, Chrome, then the terminals)

- [x] **G1. Close the issue as Won't fix.** In tab 2, paste this and press Enter, then open the E1
      issue:
      ```
      http://127.0.0.1:4317/review/issues?project=<user>_dashboard&area=CL07%20test
      ```
      Choose `Won't fix...` in its `STATUS` select. Type `CL07 test issue, nothing to fix` and press
      `WON'T FIX`.
      Pass: a dialog `WON'T FIX DASH-D1-NNN` with the line
      `Why will this not be fixed? The reason is kept in the ticket's notes.`; after it, the dialog
      closes and the status badge reads `WON'T FIX`.
      <!-- src: web/src/issues/IssueEditor.tsx WontFixDialog, WONT_FIX_LINE, statusOptions ("Won't fix...") -->
      Fail: a red line under `REASON`. Paste it.

      **Seen:**
      ```
      [agent] PASS: issue DASH-D1-069 (sandbox) opened from the `area=CL07%20test` list; Status options `Open, In progress, Blocked, Won't fix...`. Choosing `Won't fix...` opened dialog `WON'T FIX DASH-D1-069` with `Why will this not be fixed? The reason is kept in the ticket's notes.` and REASON; typed `CL07 test issue, nothing to fix`, pressed WON'T FIX: dialog closed, Status value wont_fix, editor badge `WON'T FIX`, no red line.
      ```
- [x] **G2. Delete the three screenshots: the dialog names the context.** Click `Captures`. Delete
      the C1, D1 and F2 cards (names in the C1, D1 and F2 Evidence boxes), each with its trash icon, then
      `MOVE TO TRASH`.
      Pass:
      - The C1 dialog reads `Attached to DASH-D1-NNN: the attachment goes with it.` and
        `Captured context removed`.
      - The D1 dialog reads `Captured context removed`.
      - The F2 dialog has no `Captured context removed` line.
      - Each delete toasts `<name> moved to the trash`, and the three cards are gone.
      <!-- src: web/src/captures/CapturesScreen.tsx DeleteCaptureDialog (CONTEXT_REMOVED when plan.context, "Attached to "), deleted() toast; server/captures.py CaptureStore.delete (context unlinked, never to the trash) -->
      Fail: an error in a dialog, or a card stays. Paste the error.

      **Seen:**
      ```
      [agent] PASS: sandbox server run with XDG_DATA_HOME=$SB/xdg, so the three images went to the sandbox's Trash ($SB/xdg/Trash/files), not yours (checked: none of the three names in ~/.local/share/Trash). C1 dialog: `Moved to the trash: $SB/shots/Screenshot from 2026-10-18 17-47-50.png`, `Removed (the trash keeps the same image): ...`, `Attached to DASH-D1-069: the attachment goes with it.`, `Captured context removed`. D1 dialog: has `Captured context removed`, no Attached line. F2 dialog: no `Captured context removed`. Toasts `<name> moved to the trash` for each; all three cards gone.
      ```
- [x] **G3. The context files went with them.**
      ```
      cd /home/<user>/projects/<user>_dashboard && grep -l cl07 data/captures/*.context.json | wc -l
      ```
      Pass: `0` (it was `2` in D3).
      Fail: another number. Paste it.
      > Expected, do not report: if no context file is left at all, `grep` also prints
      > `No such file or directory` before the `0`.

      **Seen:**
      ```
      [agent] PASS: in the sandbox dash folder:
      $ cd $DS && grep -l cl07 data/captures/*.context.json | wc -l
      ugrep: warning: data/captures/*.context.json: No such file or directory
      0
      (the expected no-such-file line: no context file is left at all).
      ```
- [x] **G4. The ticket is closed.**
      ```
      cd ~/projects/<user>_mind && venv/bin/<user> ticket list --target <user>_dashboard --all --query "CL07 test issue" | grep -E "DASH-"
      ```
      Pass: one row with your E1 id and `wont_fix`.
      Fail: an `open` row, or no row. Paste the output.

      **Seen:**
      ```
      [agent] PASS: sandbox brain ($BR, its projects.yaml routes <user>_dashboard to the sandbox copy):
      $ <user> ticket list --target <user>_dashboard --all --query "CL07 test issue" | grep -E "DASH-"
      DASH-D1-069  bug   wont_fix  medium    user_report    <user>_dashboard  CL07 test issue: captured context
      Your live tickets.db has no CL07 ticket (read-only count: 0).
      ```
- [x] **G5. Remove the extension.** Open `chrome://extensions`, press `Remove` on the
      `<user>_mind capture` card and confirm.
      Pass: the card is gone, and so is the icon in the toolbar.
      Fail: the card stays. Paste any message.
      > Expected, do not report: switching Developer mode off again is up to you; it changes nothing
      > here.

      **Seen:**
      ```
      [agent] For you: removing it from your Chrome is yours. In the sandbox Chrome the Remove button opened a confirmation that headless could not click, so the card stayed; that profile is deleted with the sandbox.
      ```
- [x] **G6. Stop the test page and remove its folder.** In the B2 terminal press Ctrl-C, then:
      ```
      rm -r ~/capture-test && ls ~/capture-test
      ```
      Pass: Ctrl-C prints `Keyboard interrupt received, exiting.`, and `ls` prints
      `ls: cannot access '/home/<user>/capture-test': No such file or directory`.
      <!-- src: Python 3.12 http.server.test() "Keyboard interrupt received, exiting." -->
      Fail: an `rm:` error. Paste it.
      > Expected, do not report: `ls` prints its "cannot access" line on purpose. It proves the
      > folder is gone.

      **Seen:**
      ```
      [agent] For you: the Ctrl-C line. The rm part was checked: `rm -r $SB/home/<user> && ls $SB/home/<user>` printed `ls: cannot access '$SB/home/<user>': No such file or directory`. The `Keyboard interrupt received, exiting.` line could not be produced: a server started in the background from a script ignores SIGINT, so it was stopped with SIGTERM instead.
      ```

When everything is marked, close tabs 2 and 3 and press `SEND BACK` in tab 1. Check once more that no
evidence holds your token.

---

## Known limits

**Accepted on the ticket** (DASH-D1-011):
- **Some addresses in console text keep part of their query** (F7). A relative address right after
  `>` or `;` (`<td>/api?k=…`), an address written without `http://` (`localhost:5173/api?k=…`), and
  a number after a colon at the end of a query (`?auth=u:123456` becomes `:123456`) can carry part of
  a query into the captured context.
- **One invisible character** (F9). A page that puts U+FEFF right before an address's `?` gets that
  query past the extension. It reaches only your local dashboard, which removes it before storing
  anything.
- **Relative addresses are cleaned twice, by the same rule.** A `/path?k=…` in console text loses
  its query in the extension before it leaves the browser, and the dashboard applies the same rule
  again before storing it (fixed in 2671620; the F7 cases above are the ones neither catches).
  <!-- src: extension/lib/strip.js IN_TEXT (the server's strip_text_urls rule); server/captures.py strip_text_urls -->
- **The storage lock across a browser restart is unverified.** The extension closes its storage to
  the scripts it puts into your pages each time it starts. Whether Chrome keeps that across a
  browser restart, before the extension wakes, was not checked. A changed dashboard address is
  refused either way; reading the token in that moment is the open question.

**Open finding this run can meet:**
- **Batch Copy waits for the capture list** (F6). If the capture list keeps failing to load, `COPY`
  in the batch dialog stays greyed under `Reading captured context…`.

**How the extension works, so it is not mistaken for a fault** (extension/README.md, Limits):
- The console is the current page's: a reload or a new page starts it again. Requests are kept per
  tab across pages.
- A request to another site is seen only when the extension may access that site too (127.0.0.1 and
  localhost always). A request still running when the context is sent is not listed.
- If Chrome stops the extension's background worker, it starts again within 30 seconds or at the
  next tab event. A screenshot that lands in that gap gets nothing on its own; the hotkey still works.
- A secret logged as plain text, not inside an address, is only cut to 2,000 characters. Only
  addresses are cleaned.
- A logged object is written out to 4 levels and 50 keys or items per level.

**Not covered here:**
- **Covered by tests only:** the server refusing a context from a web page's Origin or without the
  token, a body over 1 MB, the 200-line and 2,000-character caps, and a tampered dashboard address
  in the extension's storage.
- **Firefox:** not supported (ruling R-D35).
- **Not covered by this checklist:** the rest of Captures and Issues (checklists 02, 04 and 06).

## Dev command appendix

| Command | What it does |
|---|---|
| `git branch --show-current`, `git log -1 --format=%h` | P1: shows the branch and commit under test; writes nothing |
| `<user>-dashboard` | P2: builds the web app if its code changed, starts the server on 127.0.0.1:4317, opens the browser |
| Ctrl-C in the `<user>-dashboard` terminal | P2: stops the running server |
| `echo "http://127.0.0.1:4317/#token=$(cat …/data/token)"` | A4: prints the start URL with your token in your terminal only; writes nothing |
| `mkdir -p ~/capture-test && printf '%s\n' … > ~/capture-test/index.html` | B1: writes the test page into a scratch folder |
| `python3 -m http.server 8765 --bind 127.0.0.1` | B2: serves the test page on this machine only, until Ctrl-C |
| `ls -t data/captures/*.context.json`, `grep -c …` | C3: reads the newest stored context; writes nothing |
| `grep -l cl07 data/captures/*.context.json \| wc -l` | D3, G3: counts this page's context files; writes nothing |
| `venv/bin/<user> ticket list --target <user>_dashboard …` | E1 (optional), G4: lists tickets; writes nothing |
| `rm -r ~/capture-test` | G6: removes the scratch folder |

No step spends money and nothing is pushed. The dashboard writes the following, and nothing else:
- one ticket, through the brain's own functions (E1, G1);
- the three screenshots' copies and their context files, which G2 removes (C, D, F, G2);
- this checklist's marks;
- three screenshots moved to the Trash (G2).

Chrome keeps the extension, its link and opt-ins until G5, and the Include in packet choice for the
E1 issue.
