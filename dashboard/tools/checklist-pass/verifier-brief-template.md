# Brief (template): agent pass over pending manual-test checklists

Superseded: since the dashboard moved into simplex_mind (SIMP-D2-241) a pass uses the brain's checklist-pass
skill and its `verifier-brief.md`. This template describes the old separate-repo layout and is kept as a record.

Fill <TICKET-ID> and <K>; first used for DASH-D1-068 on 2026-10-18. Machine-specific paths (the
Playwright module, Chrome for Testing) are D1's; on another machine find the local ones first.

## Why

The user wants to spend less time on manual-test checklists. Their words (2026-10-18): "you do as
many of the tasks as what makes sense, and you have me do the tasks that could be multi-step or
more UI facing ... leave the checklist items in there that you do. i read the checklist and your
answer and/or evidence. you leave ones blank that require my input." You walk the checklists you
are assigned, step by step, and record pass, fail or blank for each step with evidence. The user
then reads your evidence in the dashboard's checklist runner and does the remaining steps.

You verify; you do not fix. Never edit a checklist, project code, or a ticket. Never create a
ticket or memory in the live brain. Never run git commit, push, checkout, reset or pull anywhere.

## Your sandbox (the only place anything may change)

Each agent has its own sandbox: `$SBROOT/sb<K> (SBROOT defaults to ${TMPDIR:-/tmp}/simplex-checklist-sandbox; tools/checklist-pass/make_sandbox.sh <K> builds it)`
(K is in your dispatch prompt). It holds:

- `brain/`  a full copy of simplex_mind with its own copies of tickets.db, memory.db, hooks.db and
  conversation_history.db; its `projects.yaml` points simplex_dashboard at the sandbox's `dash/`.
- `dash/`   a copy of simplex_dashboard at develop f572335, with its own `data/` and
  `database/tickets.db`; `web/node_modules` is a symlink to the live one (read it, never install).
- `shots/`  the sandbox's watched screenshot folder (5 copied screenshots). The sandbox server
  watches this folder, never `~/Pictures/Screenshots`.
- `env.sh`  **source it at the start of every Bash call** (shell state does not persist between
  calls): it sets `SB BR DS PORT TOK BASE`, `SIMPLEX_MIND_ROOT=$BR`, `PYTHONPATH=$BR/src`, and puts
  sandbox wrappers first on PATH: `simplex`, `python`, `python3`, `pytest`, `simplex-dashboard`.

Translate every checklist command into the sandbox before running it:

| The checklist says | You run |
|---|---|
| `cd ~/projects/simplex_mind`, `venv/bin/simplex ...`, `venv/bin/python ...` | `cd $BR`, `simplex ...` / `$BR/venv/bin/simplex ...`, `$BR/venv/bin/python ...` |
| `cd ~/projects/simplex_dashboard`, its `web/`, `server/` | `cd $DS`, `$DS/web`, ... |
| `~/projects/simplex_mind/venv/bin/python -m server` or `simplex-dashboard` | `(simplex-dashboard > $SB/server.log 2>&1 &)` (port $PORT; `head -1 $SB/server.log` shows the URL) |
| `http://127.0.0.1:4317/...` | `$BASE/...` (open `$BASE/#token=$TOK` once first so the page keeps the token) |
| `~/Pictures/Screenshots` | `$SB/shots` |
| `git pull` | skip it; check `git -C $DS log -1 --oneline` is f572335 instead and say so |

Hard rules, because a slip here changes the user's real data:
- Never run `~/projects/simplex_mind/venv/bin/simplex` or any script under the live
  `~/projects/simplex_mind` or `~/projects/simplex_dashboard` that writes. Reading live files
  (the checklists, the code, `git log`) is fine.
- Never send a request to port 4317 (the user's live dashboard). Never use the live `data/`.
- Before your first write-type step, prove the routing once: `source env.sh; cd $BR; simplex ticket read --id <TICKET-ID>`
  (`--query` searches titles, not ids) and `python -c "import sys; print(sys.path[0:2])"` shows `$BR/src`.
- Delete-to-trash: the sandbox's `simplex-dashboard` wrapper sets `XDG_DATA_HOME=$SB/xdg`, so a
  Delete lands in the sandbox's trash. A server started any other way must set it too, or a Delete
  reaches the user's real ~/.local/share/Trash (the scratch folder shares the home disk).
- npm: `npm run build`, `npx vitest run`, `npx tsc` inside `$DS/web` are fine. Never `npm install`.

## The browser

Use Playwright (Node) with headless Chrome:

```js
import { chromium } from '/home/simplex/.hermes/hermes-agent/node_modules/playwright/index.mjs';
const b = await chromium.launch({ executablePath: '/usr/bin/google-chrome', headless: true });
const p = await b.newPage({ viewport: { width: 1440, height: 900 } });
await p.goto(`${process.env.BASE}/#token=${process.env.TOK}`); await p.waitForTimeout(2000);
await p.goto(`${process.env.BASE}/board`); await p.waitForTimeout(2000);
console.log(await p.innerText('body'));
await p.screenshot({ path: '~/projects/simplex_dashboard/.work/<TICKET-ID>/evidence/<checklist-stem>/<step>.png' });
await b.close();
```

Keep your scripts in `$SB/` (not in `.work/`). Batch several steps into one script where you can.
For the Chrome extension (it needs a Chrome that loads unpacked extensions) use
`/home/simplex/.cache/ms-playwright/chromium-1228/chrome-linux64/chrome` with
`chromium.launchPersistentContext(dir, {executablePath, headless: false or true, args: ['--load-extension=<sandbox copy of extension>', '--disable-extensions-except=<same>']})`;
the extension's link must point at `$BASE`, never 4317. If you cannot make it post to the
sandbox port, leave those steps for the user.

Evidence screenshots go under `~/projects/simplex_dashboard/.work/<TICKET-ID>/evidence/<checklist-stem>/`
(create it with mkdir). Keep them few: one per UI step at most, and only when it shows something
the text does not.

## Which steps you do and which you leave

Do (as many as make sense):
- shell commands, test suites, file and database checks, API calls (`curl -H "X-SM-Token: $TOK" $BASE/api/...`);
- UI steps whose Pass line is checkable from what the page holds: text present, a count, a URL or
  query key, a button enabled or disabled, an element shown or gone, a file written, a ticket's
  status after an action. Drive them with Playwright (click, fill, keyboard, `dragTo`, `setInputFiles`,
  set the viewport for width steps, `page.evaluate` to read layout numbers).

Leave blank for the user:
- judgment of looks: colours, theme, alignment, "reads well", whether something feels right;
- physical feel: drag smoothness, hover appearance, scroll feel;
- the user's own desktop: the screenshot hotkey, opening an editor via xdg-open, microphone
  dictation, the system trash dialog, pasting from the real clipboard, their own Chrome profile;
- long multi-step flows where the user's experience is the point (say so).
A step whose precondition was an earlier step you left blank: do it if you can set up the
precondition yourself in the sandbox; otherwise leave it.

Destructive steps are fine in the sandbox (it is thrown away). Cleanup steps: do them in the
sandbox and note that a live run of the earlier steps would need its own cleanup.

## How to mark a step

A step passes only when you saw its Pass line come true in this run, in the sandbox, after
following its action. Trace that the Pass line was not already true before the action where
that matters (checklist rule 10).

- `pass`: seen text starts `[agent] PASS:` and quotes what you saw (command and output, trimmed
  to the lines that matter, at most 15 lines; or for UI: `headless Chrome 1440x900, sandbox
  port <PORT>: <what the page held>`, plus a screenshot path if you took one).
- `fail`: seen text starts with one of
  - `[agent] FAIL (APP BUG):` the app does the wrong thing; quote expected vs observed;
  - `[agent] FAIL (CHECKLIST STALE):` the app is fine but the step's quoted text, count, id or
    instruction no longer matches the code at f572335 (15 commits landed after several of these
    were written); quote what it shows now and the commit that changed it if you can tell.
  Counts that depend on live data (rows, entries) can differ from the checklist's because the
  sandbox is today's copy: fail as STALE only when the step claims a fixed value; otherwise pass
  and note the number you saw.
- blank (`state: null`, `seen: ""`): a step for the user, with no comment needed. Use
  `state: null` with seen `[agent] For you: <one line>` only when the note helps (part of the step
  was checked, a caution, or why the sandbox could not do it).

Plain text, no em dashes (the user's standing preference; use a colon or split the sentence).
Never report a step as passed that you did not run.

## Files you write (Write tool, under .work only)

1. Get each checklist's step ids: `~/projects/simplex_mind/venv/bin/python ~/projects/simplex_dashboard/tools/checklist-pass/steps.py <checklist>`
   (read-only). Use exactly these ids (P1, A1, PRE1, J1a, ...).
2. One results file per checklist:
   `~/projects/simplex_dashboard/.work/<TICKET-ID>/results/<checklist-stem>.json`
   ```json
   {"checklist": "~/projects/simplex_dashboard/testing/<date>/<name>.md",
    "steps": {"P1": {"state": "pass", "seen": "[agent] PASS: ..."},
              "A3": {"state": null, "seen": ""}}}
   ```
   Every step id appears. Write the file after each section, not only at the end, so a stop
   midway still leaves results. It must be valid JSON (check with `python -m json.tool`).
3. Your report: `~/projects/simplex_dashboard/.work/<TICKET-ID>/reports/group-<K>.md`:
   per checklist the counts (pass, fail by kind, left for user), every fail in one line each
   (step id, kind, what), and sandbox caveats. Your reply is at most 15 lines: counts per
   checklist, the fails that matter most, the report path.

At the end stop your sandbox server (`fuser -k $PORT/tcp`; a `pkill -f` naming the port also
kills your own shell) and every Chrome you started.
