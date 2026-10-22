# Agent office — manual tests (SIMP-D2-161)

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `02-2026-10-11_agent-office-manual-tests_reviewed.md`. Ticket SIMP-D2-161 closes only on your marks.

**Verified against:** a35b6f7
**Covers:** office, src/utils/agent_skills/agent_office, src/simplex_cli/cli.py, tests/test_agent_office_watch.py, tests/test_agent_office_server.py, CLAUDE.md
**Branch under test:** develop — this check is only valid on a checkout that carries the
code (a different branch runs different code; verify after the merge, not before).

What this is: `simplex office up` starts one small Python program on this computer. It
reads the files Claude Code writes for each subagent and serves a page where every running
subagent is a character at a desk, with its type and its current step under it. Nothing is
installed, no setting is changed, and nothing starts it but you.

`develop` carries this as merge `750c041`. **It is not pushed.** Sections A to F run on this
machine as it is. Section G is for the Ubuntu machine and needs the push first.

## Prerequisites

- [ ] Git Bash in `H:/projects/simplex_mind` with the venv active (prompt starts with `(venv)`):
      ```
      cd /h/projects/simplex_mind
      source venv/Scripts/activate
      ```
      PowerShell: `venv\Scripts\Activate.ps1`. Inside a Claude session the venv is not
      active: use `! venv/Scripts/simplex.exe ...` instead of `! simplex ...`.
- [ ] `git branch --show-current` prints `develop`.
- [ ] `git log --oneline -1` prints a line starting `fd972d8`, or a later commit.

---

## A. The tests (Git Bash)

- [ ] **A1. The office's own tests pass.**
      ```
      python -m pytest tests/test_agent_office_watch.py tests/test_agent_office_server.py
      ```
      Pass: the last line reads `71 passed in` followed by a time.
      Fail: any `failed` or `error`. Paste the last ten lines under this box.
      <!-- src: tests/test_agent_office_watch.py, tests/test_agent_office_server.py -->

      Expected — do not report: the run takes 5 to 15 seconds and one test starts and stops
      a real office on a spare port.

---

## B. Start it and look at it (Git Bash, then your browser)

- [ ] **B1. Nothing is running before you start.**
      ```
      simplex office status
      ```
      Pass: `STOPPED nothing on port 3333 - start it with: simplex office up`
      <!-- src: src/utils/agent_skills/agent_office/office_cmd.py cmd_status -->
      Fail: a line starting `RUNNING` or `BUSY`. If it says `RUNNING`, run
      `simplex office down` and repeat this step.

- [ ] **B2. Start it. The page opens in your browser.**
      ```
      simplex office up --open
      ```
      Pass: these two lines (the pid number will differ), and a browser tab opens on
      `http://127.0.0.1:3333`:
      ```
      OK office running at http://127.0.0.1:3333 (pid 60496)
         stop it with: simplex office down
      ```
      <!-- src: src/utils/agent_skills/agent_office/office_cmd.py cmd_up -->
      Fail: a line starting `ERROR`, or a line starting `WARN the office is watching 0 folders`.
      Paste it under this box.

- [ ] **B3. The page shows the office.** Look at the browser tab.
      Pass, all of these:
      - a pixel-art office room, with two characters labelled `You` and `Claude`;
      - a green `LIVE` chip at the top right of the title bar;
      - a panel on the right headed `# office-general`, with the greyed-out line
        `Chat is not connected yet.` at the bottom.
      Fail: a blank page, a chip reading `OFFLINE`, or missing or broken pictures.

      Expected — do not report:
      - the first load takes a few seconds (the two room pictures are 19 MB each);
      - the page scales itself to fit the browser window;
      - the two characters sometimes walk to the coffee machine or the water cooler, and
        the title bar cycles `Dawn` / `Day` / `Dusk` / `Night` every ten minutes. That is
        decoration; it says nothing about any work;
      - there is no sound until you click somewhere on the page.

- [ ] **B4. Status sees the page you opened.**
      ```
      simplex office status
      ```
      Pass: one line starting `RUNNING http://127.0.0.1:3333 - ` that contains
      `1 page(s) open` and `watching 2 folder(s)`, and no line starting `WARN`.
      <!-- src: src/utils/agent_skills/agent_office/office_cmd.py cmd_status -->
      Fail: `0 page(s) open` while the tab is open, or a `WARN` line.
      If the folder count is not 2, write the number here: ____ (it is the brain's own
      transcript folder plus one per registered project that has sessions).

---

## C. Watch a real agent (inside a Claude Code session, with the page visible)

Every step in this section runs **inside a Claude Code session** started in
`H:/projects/simplex_mind` (an already open one works; any branch). Keep the browser tab
where you can see it. This costs one short agent run.

- [ ] **C1. A new agent walks in.** Type this prompt in the Claude Code session:
      ```
      question: start one Explore agent in the background. Its task: read README.md, then PRIVACY.md, then pyproject.toml, one file at a time, and report the size of each. Do nothing else.
      ```
      Pass: within about 5 seconds a third character walks in from the door and stops at
      the filing cabinet, with the label `Explorer`; the right panel gains a line
      starting 📋 from a sender named `Explore`.
      Fail: nobody appears within 30 seconds. Paste the output of
      `! venv/Scripts/simplex.exe office status` under this box.

- [ ] **C2. The page shows what it is doing.** Keep watching the right panel.
      Pass: lines starting ⚡ appear, among them `reading README.md`, `reading PRIVACY.md`
      and `reading pyproject.toml`, and the second line under the `Explorer` label
      changes to the latest one.
      Fail: no ⚡ line with those three file names. Paste the panel's last lines under
      this box.

      Expected — do not report: only the file's name is shown, never its folder, and
      never what the agent was told or what it found.

- [ ] **C3. It leaves when it has really finished.** Wait until the Claude Code session
      shows the agent's report.
      Pass: within about 40 seconds of that report the right panel shows `✅ done` and the
      character walks to the door and disappears.
      Fail: it is still in the room 4 minutes after the report.

      Expected — do not report: a character stays at least 30 seconds even when its agent
      was quicker, and the page notices a finished agent about 5 seconds after its last
      line.

- [ ] **C4. The office's log agrees.** Back in Git Bash:
      ```
      awk '/office listening on/{n=0} /agent_completed/{n++} END{print n+0}' logs/office.log
      ```
      Pass: `1` or a higher number (agents finished since the office started in B2).
      Fail: `0`.
      <!-- src: src/utils/agent_skills/agent_office/office_server.py Office.tick (_log) -->

---

## D. Only this computer can reach it (Git Bash, office still running)

- [ ] **D1. It listens on this computer only.**
      ```
      netstat -an | grep ":3333 " | grep LISTENING
      ```
      Pass: exactly one line, and it shows `127.0.0.1:3333`:
      `  TCP    127.0.0.1:3333         0.0.0.0:0              LISTENING`
      Fail: a line showing `0.0.0.0:3333` or `[::]:3333`.

- [ ] **D2. A request under another site's name is refused; its own name is served.**
      ```
      curl -s -o /dev/null -w "%{http_code}\n" -H "Host: evil.example" http://127.0.0.1:3333/health
      curl -s -o /dev/null -w "%{http_code}\n" http://127.0.0.1:3333/health
      ```
      Pass: `403` then `200`.
      Fail: `200` on the first line.
      <!-- src: src/utils/agent_skills/agent_office/office_server.py _Handler._allowed -->

- [ ] **D3. It serves its own page files and nothing else, and cannot be stopped by a stranger.**
      ```
      curl -s -o /dev/null -w "%{http_code}\n" --path-as-is "http://127.0.0.1:3333/sprites/../../pyproject.toml"
      curl -s -o /dev/null -w "%{http_code}\n" -X POST http://127.0.0.1:3333/shutdown
      simplex office status
      ```
      Pass: `404`, then `403`, then a line starting `RUNNING` (it is still up).
      Fail: `200` on either of the first two lines, or `STOPPED`.
      <!-- src: src/utils/agent_skills/agent_office/office_server.py resolve_static, do_POST -->

- [ ] **D4. The page loads nothing from the internet.** In the browser tab press F12,
      open the Network tab and reload the page.
      Pass: every row's address starts with `http://127.0.0.1:3333/`.
      Fail: any row pointing anywhere else. Write its address here: ____

---

## E. The demo room (optional; browser, office still running)

- [ ] **E1. See a full room without running any agent.** Open this address in the browser:
      ```
      http://127.0.0.1:3333/?sim
      ```
      Pass: the chip at the top right reads `SIM` and scripted characters come and go.

      Expected — do not report: everything in this demo is invented, including the lines
      in the right panel. It is upstream's built-in demo, it only runs with `?sim` in the
      address, and it is not connected to anything. Close the tab or remove `?sim` to
      return to the real room.

---

## F. Stop it (Git Bash), then start and stop it by asking

- [ ] **F1. Stop it.**
      ```
      simplex office down
      ```
      Pass: `OK office stopped`, and within about 5 seconds the chip on the page turns to
      `OFFLINE`.
      Fail: a line starting `ERROR`.
      <!-- src: src/utils/agent_skills/agent_office/office_cmd.py cmd_down -->

- [ ] **F2. It is really gone, and stopping twice is harmless.**
      ```
      simplex office status
      simplex office down
      ```
      Pass:
      ```
      STOPPED nothing on port 3333 - start it with: simplex office up
      OK office is not running (nothing on port 3333)
      ```

F3 and F4 run **inside a Claude Code session started after commit `fd972d8`**, in
`H:/projects/simplex_mind` on `develop`. The phrases are written in CLAUDE.md, and a session
reads that file once, when it starts. The first block of each step is a message you type to
Claude, not a shell command.

- [ ] **F3. Typing `office up` starts it.** In that Claude Code session, send this as the
      whole message:
      ```
      office up
      ```
      Then, in Git Bash:
      ```
      simplex office status
      ```
      Pass: the session runs the command and answers with a line starting
      `OK office running at http://127.0.0.1:3333 (pid `, a browser tab opens on the room,
      and Git Bash prints a line starting `RUNNING http://127.0.0.1:3333`.
      Fail: the session talks about the words and runs nothing, or Git Bash prints `STOPPED`.
      <!-- src: CLAUDE.md "Fixed phrases"; src/utils/agent_skills/agent_office/office_cmd.py cmd_up -->

      Expected — do not report: Claude Code may ask your permission to run the command;
      allow it. A session that was opened before that commit treats the phrase as ordinary
      words.

- [ ] **F4. Typing `office down` stops it.** In the same Claude Code session, send:
      ```
      office down
      ```
      Then, in Git Bash:
      ```
      simplex office status
      ```
      Pass: the session answers `OK office stopped`, and Git Bash prints
      `STOPPED nothing on port 3333 - start it with: simplex office up`.
      Fail: Git Bash prints a line starting `RUNNING`.
      <!-- src: CLAUDE.md "Fixed phrases"; src/utils/agent_skills/agent_office/office_cmd.py cmd_down, cmd_status -->

---

## G. On the Ubuntu machine (after `develop` is pushed)

Not possible until you tell me to push `develop`. Then, in a terminal on that machine.
**Do G1 only while no Claude Code session is open in that simplex_mind folder**: it
switches the checkout to `develop`, and a session working on a project branch there would
be on the wrong branch from that moment (the branch-drift marker would fire).

- [ ] **G1. It runs there with no Node involved.**
      ```
      cd ~/projects/simplex_mind && git checkout develop && git pull && source venv/bin/activate
      python -m pytest tests/test_agent_office_watch.py tests/test_agent_office_server.py
      simplex office up --open
      simplex office status
      ```
      Pass: `71 passed in`, then `OK office running at http://127.0.0.1:3333 (pid ` and a
      browser tab showing the room as in B3, then a line starting `RUNNING`.
      Fail: any `failed`, any `ERROR`, or a `WARN the office is watching 0 folders` line.
      Paste it under this box.

- [ ] **G2. A real agent appears there too.** Repeat C1 to C3 in a Claude Code session on
      that machine, then:
      ```
      simplex office down
      ```
      Pass: the agent walked in, showed its steps and left; `OK office stopped`.

---

## H. Your call

- [ ] **H1. The page says only what really happened.** Upstream printed invented lines in
      the right panel (for example `CI/CD pipeline is RED` and a boss answering every
      finished agent with `merged. next task loading...`). I removed them, so every line
      you saw in C comes from a real agent event.
      Pass: you agree. If you want the banter back, write so here: ____

- [ ] **H2. Anything about the look you want changed** (label size, where the labels
      sit, the port, sound). Write it here, or `nothing`: ____

---

## Known limits

- Accepted limit (SIMP-D2-161 F18): npm audit reports 2 advisories (1 moderate, 1 high) in vite and esbuild — Both are in the build tools' dev server, used only by someone running 'npm run dev' to edit the page; they are not in the committed page or the Python server. The offered fix is a breaking upgrade to vite 8.
- Accepted limit (SIMP-D2-161 F19): An agent that is killed or crashes without a final line stays in the room — It leaves after 30 minutes without activity; an agent whose last line is ambiguous leaves after 3 minutes.
- Accepted limit (SIMP-D2-161 F20): The status line shows the first 60 characters of a shell command and the first 30 of a search pattern as they are — Whatever those characters hold (a folder name, a token typed on the command line) is visible on the page; the page is served to this computer only.
- Accepted limit (SIMP-D2-161 F21): Any user account on the same computer can open the page and read the event stream — The server listens on 127.0.0.1 with no login; nothing off the machine can reach it.
- Accepted limit (SIMP-D2-161 F22): A browser tab in the background pauses the page's animation — Agents that finished while the tab was hidden walk out, and waiting agents are seated, when the tab is visible again.
- Accepted limit (SIMP-D2-161 F23): The folders to watch are fixed when the office starts — A project registered after 'simplex office up' is watched from the next 'up'; the same holds for the first session ever launched from a new checkout.
- The office exists only on a branch that carries its code, and today that is `develop`
  alone. With a project branch checked out (`animal-town`, …) `simplex office` is an
  unknown command and the page's files are not on disk, until `develop` is merged into
  that branch. Sessions on any branch are watched once the office is running from a
  checkout that has it.
- Not covered here: more than eight agents at once (extra agents wait, shown as `+N waiting`
  in the title bar; seen in an automated run, not by a person), an agent resumed after it
  finished, macOS, and browsers other than Edge and whichever one you use for section B.
- Not shown by the office at all: the main session's own steps (ticket SIMP-D2-163), and
  which session an agent belongs to when several sessions run agents at once.
- The chat box does not answer (ticket SIMP-D2-162).
- The phrases `office up`, `office down` and `office status` are an instruction to the
  agent in CLAUDE.md, not a program: they work in a Claude Code session started on a
  branch that carries them, and only when typed as the whole message.
- Whether the office keeps running after you close the terminal that started it was not
  tested. It did keep running after the command that started it returned.
- The room pictures have text painted into them (`SHIP IT`, a `CLAUDE` door plate, a board
  reading `DEPLOYING...`). That is part of the artwork, not a status.

## Dev command appendix

| Command | What it does |
|---|---|
| `source venv/Scripts/activate` | Puts `python` and `simplex` from the venv on PATH for this terminal window |
| `python -m pytest tests/test_agent_office_watch.py tests/test_agent_office_server.py` | Runs the office's tests on temp folders and spare ports; writes nothing in the repo, no spend |
| `simplex office status` | Says whether the office is running; reads only |
| `simplex office up --open` | Starts the office in the background on port 3333 and opens the page; writes `database/office_state.json` and `logs/office.log` (both local, gitignored); no spend |
| `simplex office down` | Asks the office to stop and removes `database/office_state.json` |
| `office up` / `office down` typed to Claude | The session runs `simplex office up --open` / `simplex office down` for you; no ticket, no file changed, no spend beyond the one reply |
| The `question: start one Explore agent…` prompt | One short background agent in your Claude Code session: a small model spend, no ticket, no file changed |
| `awk '/office listening on/{n=0} /agent_completed/{n++} END{print n+0}' logs/office.log` | Counts agents that finished since the office last started; reads only |
| `netstat -an \| grep ":3333 " \| grep LISTENING` | Shows which address the office listens on; reads only |
| `curl -s -o /dev/null -w "%{http_code}\n" …` | Sends one request to the office and prints only the answer's status number |
| `http://127.0.0.1:3333/?sim` | The page's built-in demo with invented agents; contacts nothing |
| `python src/utils/agent_skills/agent_office/bundle_info.py --check` | Not used above: says whether the committed page matches its source (needed only after editing `office/src`) |

Nothing here writes anything unless a step says so.
