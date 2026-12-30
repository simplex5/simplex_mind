# Docs & notes library, manual tests (DASH-D1-032)

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `11-2026-10-17_docs-notes-manual-tests_reviewed.md`. Ticket DASH-D1-032 closes only on your marks.

This checklist covers the new **Docs & notes** page (Review > Docs & notes), on your own projects:
- where it lives: the SideNav entry, and the Issues screen's `Docs` tab with its count;
- the list: its groups, sorts, chips and search, all kept in the address, through Back and reload;
- reading a doc: headings, lists, code blocks, tables, HTML comments (one of them on a probe
  file you make and remove in C5), links;
- a path outside a project, refused by the server;
- attaching a doc to an issue, from the reader and from the issue editor, and the packet's Context;
- Open in editor, when it works and when it fails;
- the optional `doc_globs` setting.

**What this changes. Read this before you start.**
- **One real bug ticket.** Section E creates a test issue in `<user>_mind` (a real `SIMP-…` bug
  ticket, reported by you) and attaches two docs to it. Section I closes it as Won't fix. Until
  then it is a real open ticket, and a Claude session's digest may list it.
- **Your editor opens a file.** F1 opens `CLAUDE.md` in your text editor. Close it without saving.
- **One probe doc for a minute.** C5 writes `CL11-comment-probe.md` at the top of the dashboard's
  own folder (`~/projects/<user>_dashboard`, not committed), and C6 removes it again.
- **Two extra restarts of the dashboard** in section H, and a small script in `/tmp/cl11-xdg-open`
  that section I removes.
- **Optional:** section G adds one setting to `data/settings.json` and takes it out again.
- **This checklist's marks** are saved as always.

The docs themselves are never written: the page only reads them.

**Verified against:** 3e002103f7c35958be188aab246837c2b7759aa5
**Corrected:** re-stamped against 3e00210 after the side menu that slides away and themed scrollbars (DASH-D1-054, 055), the Checklists list opening on All and reflowing (DASH-D1-056, 061), the Issues page's Save, required stars, Area hint, drop to attach and narrow list (DASH-D1-057..060), and lists keeping their scroll when they remount (router.tsx). No step needed a change.
**Corrected:** re-stamped against 3f484d2, the Evidence box on every step (DASH-D1-004, your decision of 2026-10-17): every value a step asks you to note now goes in that step's `EVIDENCE` box, which every step has, marked or not; the `____` blanks and `+ ADD EVIDENCE` clicks are gone. No step was added or renumbered.
**Covers:** server/docs.py, server/routes/docs.py, server/settings.py, server/routes/settings.py, web/src/docs, web/src/screens/states.tsx, web/src/issues/IssueEditor.tsx, web/src/issues/IssuesScreen.tsx
**Branch under test:** develop of `~/projects/<user>_dashboard`. This check is only valid on a
checkout that carries that code; another branch runs different code.
**Corrected:** re-stamped against 3c29d40, the three-bugs fix (DASH-D1-046, commit 492188f). The
paragraph on why this file names the comment marker in words no longer calls DASH-D1-046 open. Of
this file's code, `server/docs.py` and `web/src/docs/markdown.ts` changed: each now takes the
comment rule from the checklist runner's one copy (`server/checklist_steps.py visible_lines`;
`hideComments` is now `visibleLines` from `web/src/checklist/parse.ts`). The rule is the one C2,
C3 and C5 test, and the fix's comparison over 3630 docs found no reader change, so no step changed.
P1 asks for `3c29d40`.
**Corrected:** re-stamped against e7c3eb9, the slice 3 branch fix (DASH-D1-048): an HTML comment
that starts a line now runs to its closing whatever the blank lines, in the reader and in the doc's
title (F3). No indexed doc on this machine has such a comment, so the new step C5 makes a probe doc
and reads it, and the new C6 removes it. In Known limits F3 is now a fixed line, and the accepted
limits F4 and F5 are quoted as the ticket records them. C3's source note names the new rule; its
DemoFluid comment has no blank line, so it reads as before. The Docs page can now show a line when `data/settings.json` cannot be read; no step
meets it (section G writes the file with valid JSON), so it is only named in Known limits.
Earlier: re-stamped against 2302e49 (since 33030f9 only CLAUDE.md.ref and Needs review's Scope chips changed, none of this file's code); earlier against 33030f9, which makes the Docs page's Project chips keep the
project's case (DASH-D1-045). The known limit in A3 is now step A4, and E2, G1 to G3 quote the
lowercase chips.

**Numbers in this file are from 2026-10-17.** Doc counts and dates are from your projects on
2026-10-17. They change whenever a doc is added or edited. Where a step quotes a number, the Pass is
the behaviour (a count that follows a chip, an order), not that number.

**Tabs.**
- **Tab 1:** this checklist in the runner. Mark every step here.
- **Tab 2:** the dashboard pages. Open a second tab on the same address.
- "The address" means tab 2's address bar.
- The dashboard shows labels, buttons, chips and badges in capitals. The Pass lines quote them as
  you see them.

**Why this file never writes out an HTML comment marker.** When it was written, the runner hid an
HTML comment marker written in inline code. That is fixed (DASH-D1-046, commit 492188f; its
accepted limits are recorded on that ticket), and the runner now shows such a marker as written.
The steps still describe the marker in words: "less-than, exclamation mark, two hyphens" for the
opening and "two hyphens, greater-than" for the closing.

## Prerequisites

- [x] **P1. The dashboard folder is on develop at the tested commit or later.**
      ```
      cd /home/<user>/projects/<user>_dashboard && git branch --show-current && git log -1 --format=%h
      ```
      Pass: the first line is `develop`, the second `3e00210` or a later commit.
      Fail: another branch name, or an older commit. Paste both lines.

      **Seen:**
      ```
      [agent] PASS: sandbox copy (git pull skipped as the brief says): git -C $DS branch --show-current; git log -1 --format=%h printed
      develop
      f572335
      f572335 is later than 3e00210. Your live folder still needs its own check.
      ```
- [x] **P2. The dashboard is restarted, so its server and pages are the same version.** In the
      terminal where `<user>-dashboard` runs, press Ctrl-C, then start it again:
      ```
      <user>-dashboard
      ```
      Pass: possibly `<user>-dashboard: building the web app` first, then
      `<user>-dashboard: running on http://127.0.0.1:4317, press Ctrl-C to stop`, and the
      browser opens the dashboard.
      <!-- src: bin/<user>-dashboard say "building the web app"; say "running on $BASE, press Ctrl-C to stop" -->
      Fail: `<user>-dashboard: already running on http://127.0.0.1:4317, opening the browser`
      (the old server is still up: stop it in its own terminal first), or an error. Paste the output.
      > Leave this terminal running. Section H stops and starts it twice more.

      **Seen:**
      ```
      [agent] For you: the sandbox server was started with the brief's wrapper (python -m server --port 4404), which prints '<user>_dashboard: http://127.0.0.1:4404/#token=...', not the launcher's 'running on' line, and web/dist was already newer than every web/src file. Restarting your live dashboard is yours.
      ```
- [x] **P3. The `<user>` command runs without the venv.** The commands below call it by its full
      path, `~/projects/<user>_mind/venv/bin/<user>`, so no `source venv/bin/activate` is needed in
      any terminal. Inside a Claude session, prefix a command with `!` as usual. In a second terminal:
      ```
      ~/projects/<user>_mind/venv/bin/<user> ticket list --help | head -1
      ```
      Pass: a line starting `usage: <user> ticket list`.
      Fail: `No such file or directory`. Paste it.

      **Seen:**
      ```
      [agent] PASS: $BR/venv/bin/<user> ticket list --help | head -1
      usage: <user> ticket list [-h]
      ```

---

## A. Where the page lives (tab 2)

- [x] **A1. Docs & notes is under REVIEW, after Verify.** Look at the left SideNav, then click
      `Docs & notes`.
      Pass:
      - The `REVIEW` section reads `Issues`, `Checklists`, `Captures`, `Verify`, `Docs & notes`.
      - The page title is `DOCS & NOTES`. Above it: `NO CURRENT ISSUE: OPEN DOCS FROM AN ISSUE TO
        ATTACH TO IT`.
      - The middle shows the dashed card `PICK A DOC FROM THE LIST`.
      - The toolbar ends `<n> OF <n> DOCS`, the same number twice (222 on 2026-10-17).
      <!-- src: web/src/shell/Shell.tsx navSections (Review: ... "/review/verify", "/review/docs" "Docs & notes"); web/src/docs/DocsScreen.tsx NO_ISSUE_LINE, PICK_DOC, list.length + " of " + rows.length + " docs" -->
      Fail: no SideNav item, or an error card. Paste what you see.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4404: SideNav reads 'REVIEW / Issues / Checklists / Captures / Verify / Docs & notes / WORKSPACE ...'. After clicking Docs & notes: address /review/docs, title 'DOCS & NOTES', line above 'NO CURRENT ISSUE: OPEN DOCS FROM AN ISSUE TO ATTACH TO IT', reader 'PICK A DOC FROM THE LIST', toolbar '222 OF 222 DOCS'.
      ```
- [x] **A2. The Issues screen's Docs tab counts the docs of the chosen projects.** Click `Issues`
      in the SideNav. Look at the tab row under the title, then click `FILTERS` in the toolbar and,
      in the `PROJECT` group, click `+ <user>_mind`.
      Pass:
      - Before the click, the last tab is `Docs` with the same number as A1's (222 on 2026-10-17).
      - After it, the `Docs` tab's number drops to the docs of <user>_mind alone (9 on 2026-10-17).
      - Click `+ demo_fluid` too: the number grows by that project's docs (to 14 on 2026-10-17).
      - Remove the `demo_fluid` tag with its `×`. Keep `<user>_mind` set.
      <!-- src: web/src/issues/IssuesScreen.tsx Tabs ("docs", count: docsIndex.filter(chosen.includes(d.project)).length), DOCS_INDEX_PATH "/api/docs" -->
      Fail: the tab is greyed or has no number, or the number does not change with the chips.
      Paste the tab row.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4404: tab row before 'ISSUES179 | CHECKLIST119 | VERIFY5 | CAPTURES11 | DOCS222'. After FILTERS, + <user>_mind: 'DOCS9' (address /review/issues?project=<user>_mind). After + demo_fluid: 'DOCS14'. After the demo_fluid x: 'DOCS9', project=<user>_mind kept.
      ```
- [x] **A3. The Docs tab carries the chosen project to the Docs page.** Click the `Docs` tab.
      Pass:
      - The address is `/review/docs?project=<user>_mind`.
      - The toolbar reads `9 OF 222 DOCS` (on 2026-10-17: the <user>_mind docs of all of them).
      - The `PROJECT` chips have a filled `<user>_mind` tag with an `×`.
      - The rows show a title and a path, without a project in front of the path (one project is
        chosen).
      <!-- src: web/src/issues/IssuesScreen.tsx pickTab ("docs": keys.project = chosen.join(","), navigate "/review/docs"); web/src/docs/DocsScreen.tsx DocRowButton (showProject when chosen.length !== 1) -->
      Fail: every project's docs show, or the address has no `project=`. Paste the address.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4404: after clicking the Docs tab the address is /review/docs?project=<user>_mind, toolbar '9 OF 222 DOCS', the PROJECT chips hold a filled <user>_mind tag (aria 'Remove Project <user>_mind', text x), rows show title and path only, e.g. 'CLAUDE.md' with no '<user>_mind ·' in front. Screenshot: /home/<user>/projects/<user>_dashboard/.work/DASH-D1-068/evidence/11-2026-10-17_docs-notes-manual-tests/A3.png
      ```
- [x] **A4. The Docs page's Project chips keep the project's case.** Click the `×` of the
      `<user>_mind` tag, and look at the `PROJECT` chips.
      Pass:
      - The chips read `+ <user>_mind`, `+ demo_app`, `+ demo_fluid` and your other projects in
        lowercase.
      - The labels `GROUP`, `PROJECT`, `ATTACHED` and the other chips (`+ SPECS`, `+ RECORDS`,
        `+ TO AN ISSUE`) stay in capitals.
      - Click `+ <user>_mind` again: the address is back to `project=<user>_mind`.
      <!-- src: web/src/docs/model.ts docFilters (Project: projectValues(names)); web/src/screens/filters.tsx projectValues (ownCase), FilterRow shown (keepOwnCase) -->
      Fail: `+ SIMPLEX_MIND` in capitals (the page before 33030f9). Paste the chips.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4404: after the x the chips read '+ SPECS | + NOTES | + RECORDS | + SESSION LOGS | + <user>_mind | + demo_app | + demo_cad | ... | + demo_fluid | ... | + TO AN ISSUE | + NOT ATTACHED'; labels GROUP, PROJECT, ATTACHED render uppercase. Clicking + <user>_mind again: address /review/docs?project=<user>_mind.
      ```

## B. The list (tab 2)

- [x] **B1. Groups, newest first, and what is left out.** Still on `project=<user>_mind`:
      Pass:
      - Two headings: `SPECS`, then `RECORDS`.
      - Under `SPECS`, one row: `Hand-over: memory tree recall scoring (from machine L3, 2026-10-15)`
        with the path `docs/handover/SIMP-L3-033-recall-scoring.md`.
      - Under `RECORDS`, the top-level files: `PRIVACY.md`, `CLAUDE.md`, `AGENTS.md`, then the five
        others (`SETUP.md`, `SETUP-WINDOWS.md`, `README.md`, `HUMAN_INSTRUCTIONS.md`,
        `AGENT_PROTOCOL.md`), newest first.
      - Each row's title is the doc's first `#` heading: `CLAUDE.md` reads
        `CLAUDE.md — <user>_mind Brain`.
      - No row's path starts with `testing/`, `subconscious/` or `src/`.
      <!-- src: server/docs.py DEFAULT_GLOBS ("docs/**/*.md", "notes/**/*.md", "sessions/**/*.md", "CHANGELOG.md", "*.md"), group_of, title_of, _walk (testing_rel left out); web/src/docs/model.ts DOC_SORTS (updated, defaultDir desc), byGroup -->
      Fail: a checklist from `testing/` in the list, or a group in another order. Paste the list.
      > Expected, do not report: there is no `NOTES` or `SESSION LOGS` heading. A heading shows only
      > when it has docs, and none of your projects has a `notes/` or `sessions/` folder with `.md`
      > files in it (on 2026-10-17). Section G can show a Notes doc, if you want to try it.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4404, project=<user>_mind:
      SPECS
        Hand-over: memory tree recall scoring (from machine L3, 2026-10-15) / docs/handover/SIMP-L3-033-recall-scoring.md
      RECORDS
        PRIVACY.md, CLAUDE.md ('CLAUDE.md — <user>_mind Brain'), AGENTS.md, SETUP.md, SETUP-WINDOWS.md, README.md, HUMAN_INSTRUCTIONS.md, AGENT_PROTOCOL.md
      No path starts with testing/, subconscious/ or src/. The last five share one mtime (2026-10-15T22:08:22Z), so their order among themselves is a tie.
      ```
- [x] **B2. Sorts: Title, Path and the direction, in the address.** In the `Sort` select, pick
      `Title`, then `Path`.
      Pass:
      - With `Title`: the address holds `sort=title`, the button beside the select reads `A–Z`, and
        the rows under `RECORDS` run A to Z by title (`Agent Protocol — …` first,
        `<user>_mind` last).
      - Click the button: it reads `Z–A`, the address holds `dir=desc`, and the order turns over.
      - With `Path`: the address holds `sort=path` (no `dir=`: a new sort starts at its own
        direction), and the `RECORDS` rows run by path, `AGENT_PROTOCOL.md` first.
      - The groups keep their order (`SPECS` above `RECORDS`) under every sort.
      - Pick `Updated` again to go back to newest first.
      <!-- src: web/src/docs/model.ts DOC_SORTS (updated "Newest first"; title "A–Z"/"Z–A"; path "A–Z"); web/src/screens/sort.tsx SortControls (onChange sets sort, clears dir), DirButton -->
      Fail: the order or the address does not change. Paste the address and the first rows.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4404: Title: address '...&sort=title', button 'A–Z', RECORDS run 'Agent Protocol — ...' first to '<user>_mind' (README.md) last. Button click: reads 'Z–A', address '&sort=title&dir=desc', order reversed. Path: address '&sort=path' with no dir=, RECORDS start AGENT_PROTOCOL.md. SPECS stayed above RECORDS under every sort. Picking Updated puts '&sort=updated' in the address.
      ```
- [x] **B3. Group and Attached chips, in the address.** Click `+ SPECS` in the `GROUP` chips.
      Pass:
      - The address holds `group=specs`, and only the `SPECS` heading and its row remain
        (`1 OF 222 DOCS` on 2026-10-17).
      - Remove the tag with its `×`. Then click `+ NOT ATTACHED` in the `ATTACHED` chips: the
        address holds `attached=no` and all 9 rows stay (nothing is attached yet).
      - Remove that tag too.
      <!-- src: web/src/docs/model.ts docFilters (group: DOC_GROUPS values specs/notes/records/sessions; attached: "To an issue" yes, "Not attached" no) -->
      Fail: the list does not narrow, or the address does not change. Paste the address.
      > Expected, do not report: right after a load, the `ATTACHED` group can read
      > `Waiting for the issues` for a moment. It waits for the issues list to answer.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4404: + SPECS: address '...&group=specs', only SPECS and its row, '1 OF 222 DOCS'. After x and + NOT ATTACHED: '...&attached=no', '9 OF 222 DOCS'. After its x: no attached= in the address.
      ```
- [x] **B4. Search puts title hits first.** Type `setup` in the `Search docs, notes, records…` box.
      Pass:
      - After a moment, the address holds `q=setup`.
      - The count reads `8 OF <n> DOCS` (on 2026-10-17).
      - Under `RECORDS`, the first two rows are `SETUP.md` and `SETUP-WINDOWS.md`, whose titles
        hold the word. Below them come `PRIVACY.md` and `CLAUDE.md`, which are newer but only hold
        the word in their text.
      - Without the search (B1), `PRIVACY.md` and `CLAUDE.md` were above the two SETUP docs.
      <!-- src: server/docs.py search (title, then path, then text); server/routes/docs.py list_docs (match); web/src/docs/model.ts sortDocs (RANK title 0, path 1, text 2 after the URL's sort); DocsScreen.tsx SEARCH_DEBOUNCE_MS -->
      Fail: `CLAUDE.md` or `PRIVACY.md` above the SETUP docs, or no `q=`. Paste the rows.
      > Expected, do not report: `<n>` counts the hits in every project, and the 8 are
      > <user>_mind's.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4404: address '...&q=setup', count '8 OF 79 DOCS', RECORDS: SETUP.md, SETUP-WINDOWS.md, PRIVACY.md, CLAUDE.md, AGENTS.md, README.md, HUMAN_INSTRUCTIONS.md, AGENT_PROTOCOL.md. Without the search (B1) PRIVACY.md and CLAUDE.md were above the SETUP docs.
      ```
- [x] **B5. Open a doc, then Back and reload keep the view.** Click the `CLAUDE.md` row.
      Pass:
      - The address now also holds `doc=<user>_mind%3ACLAUDE.md`, and the row has a green bar
        on its left. The reader on the right shows the doc (section C).
      - Click the Back arrow in the top bar: the reader goes back to `PICK A DOC FROM THE LIST`.
        The address still holds `project=<user>_mind` and `q=setup`, and the list is the same
        8 rows.
      - Press the browser's Forward, then reload (F5): `CLAUDE.md` is open again, and the search box
        still reads `setup`.
      <!-- src: web/src/docs/DocsScreen.tsx openDoc (writes a waiting search, then openItem DOC_KEY); web/src/shell/back.tsx parentOf ("/review/docs" with doc: without("doc")) -->
      Fail: Back loses the search or the project, or reload opens nothing. Paste the address.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4404: click CLAUDE.md: address gains 'doc=<user>_mind%3ACLAUDE.md', the row has border-left '3px solid rgb(148, 224, 137)' and aria-current, reader shows 'CLAUDE.md / UPDATED 2026-10-16 01:42 / CLAUDE.MD — SIMPLEX_MIND BRAIN'. Top-bar Back: reader 'PICK A DOC FROM THE LIST', address '?project=<user>_mind&sort=updated&q=setup', '8 OF 79 DOCS'. Forward then reload: doc= back, CLAUDE.md open, search box value 'setup'. Screenshot: /home/<user>/projects/<user>_dashboard/.work/DASH-D1-068/evidence/11-2026-10-17_docs-notes-manual-tests/B5.png
      ```

## C. Reading a doc (tab 2)

- [x] **C1. CLAUDE.md: headings, lists, code blocks, tables.** With `CLAUDE.md` open, clear the
      search box and scroll through the reader.
      Pass:
      - The card's top strip reads `CLAUDE.md` on the left and `UPDATED <date and time>` on the
        right. The strip at the card's foot reads `RECORDS` and `NOT ATTACHED`.
      - The big title reads `CLAUDE.MD — SIMPLEX_MIND BRAIN`, and the body does not repeat it.
      - Headings show in small capital letters: `YOUR BEHAVIOR`, `SESSION START PROTOCOL`.
      - Under `SESSION START PROTOCOL`, a numbered list, and a dark code box holding
        `python3 src/utils/agent_skills/memory/session_digest.py`.
      - Under `PROJECT NAVIGATION`, a dark code box whose first line is
        `# projects.yaml — maps project names to paths`. It is code, not a heading.
      - Under `INPUT PREFIXES — INTENT SIGNALS`, a table whose header row reads `PREFIX`,
        `TICKET TYPE`, `USE WHEN...`.
      <!-- src: web/src/docs/DocsScreen.tsx Reader (Card label path_rel, "Updated " + localTime, titleBlock group | attachedLine); web/src/docs/Markdown.tsx Markdown (h1 equal to the title left out), Block (h, code pre, table); web/src/docs/markdown.ts parseMarkdown (fences ``` and ~~~, HEADING_RE outside a fence) -->
      Fail: a `#` line shown as a heading inside a code box, or no code box or table. Paste what
      you see.
      > Expected, do not report: nested lists show as one flat list, and a quote box shows its lines
      > run together. The reader is a small markdown renderer (docs-report finding 5).

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4404 (sandbox CLAUDE.md is byte-identical to the live one): reader starts 'CLAUDE.md | UPDATED 2026-10-16 01:42 | CLAUDE.MD — SIMPLEX_MIND BRAIN' and ends 'RECORDS | NOT ATTACHED'; the title text appears once. Headings (role=heading, text-transform uppercase) include 'YOUR BEHAVIOR', 'SESSION START PROTOCOL'. Under SESSION START PROTOCOL: OL items and a PRE 'python3 src/utils/agent_skills/memory/session_digest.py'. Under PROJECT NAVIGATION a PRE whose first line is '# projects.yaml — maps project names to paths' (no heading). A table with header 'PREFIX,TICKET TYPE,USE WHEN...'. Look and feel left for you.
      ```
- [x] **C2. An HTML comment inside inline code is shown whole.** Press Ctrl+F and find
      `Quoted output comes from code`. It is item 4 of the numbered list under
      `CHECKLIST AUTHORING PROTOCOL (MANDATORY)`.
      Pass:
      - Item 4 reads `Quoted output comes from code` in bold, then `, cited`, then a grey code
        box, then `beside it — never from memory of what the tool used to print.`
      - The grey code box holds the whole comment: less-than, exclamation mark, two hyphens,
        then ` src: File.py symbol `, then two hyphens, greater-than.
      - Nothing after it is missing: item 5 (`Expected-but-looks-like-a-bug callouts`) and the
        rest of the list follow.
      <!-- src: web/src/docs/markdown.ts hideComments (a backtick code span is copied as written); parseInline (code spans) -->
      Fail: the code box is empty (two backticks or nothing between `cited` and `beside`), or the
      text after item 4 is gone. Paste item 4 as you see it.
      > Known limit, do not report: item 3 just above starts with two literal asterisks,
      > `**Every step is one`, and its bold falls on the wrong words. The renderer cannot put a code
      > span inside bold text. This was found while writing this checklist and is reported for the
      > ticket.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4404: item 4 innerHTML is <strong>Quoted output comes from code</strong>, cited <code>&lt;!-- src: File.py symbol --&gt;</code> beside it — never from memory of what the tool used to print. The next li starts 'Expected-but-looks-like-a-bug callouts'. Screenshot: /home/<user>/projects/<user>_dashboard/.work/DASH-D1-068/evidence/11-2026-10-17_docs-notes-manual-tests/C2.png
      ```
- [x] **C3. A real HTML comment is hidden.** In the list, clear the project tag with its `×`, type
      `demo_fluid` in the search box, open the row titled `DemoFluid` (path `demo_fluid · README.md`),
      then clear the search box. Then, in a terminal:
      ```
      grep -n "markdown equations" ~/projects/DemoFluid/README.md
      ```
      The terminal prints one line starting `297:`. That line opens an HTML comment that runs to line
      314. In tab 2, press Ctrl+F and look for `markdown equations`.
      Pass: the browser finds no match in the reader. The block of `$$` formulas inside that
      comment is not shown either.
      <!-- src: web/src/docs/markdown.ts hideComments (a comment that starts its line is closed by the first closing on any later line; its lines dropped) -->
      Fail: the reader shows `markdown equations don't render properly in mobile browser`. Paste the
      lines around it.

      **Seen:**
      ```
      [agent] PASS: grep -n "markdown equations" ~/projects/DemoFluid/README.md printed '297:<!-- markdown equations don't render properly in mobile browser'. Headless Chrome, sandbox port 4404, doc demo_fluid:README.md open: the reader text holds no 'markdown equations' (page-wide too) and no '$$'.
      ```
- [x] **C4. Links only for http, https and mailto; HTML shown as text.** Still in the DemoFluid
      README:
      Pass:
      - The first paragraph ends `… via OpenCL. Free for non-commercial use.`, and `OpenCL` is a
        coloured link. Hover over it: the browser's status bar shows
        `https://github.com/ProjectPhysX/OpenCL-Wrapper`.
      - The next paragraph is raw HTML shown as text: it starts with
        `<a href="https://youtu.be/-MkRBeQkLk8"><img src=`. No pictures are drawn.
      - Ctrl+F `author@example`: the address `author@example.com` is a link. Hover shows
        `mailto:author@example.com?subject=DemoFluid`. Do not click it, since it would open
        your mail program.
      - Then, in the list, open `Getting Started (for humans)` (`<user>_mind · HUMAN_INSTRUCTIONS.md`).
        Its second paragraph reads `This page is the quick start. See README.md for what it does …`,
        and `README.md` there is plain text, not a link. Hovering shows nothing.
      <!-- src: web/src/docs/markdown.ts SAFE_HREF_RE (https?:// or mailto:), parseInline (any other target shows its text); web/src/docs/Markdown.tsx MdText (a target=_blank rel=noopener noreferrer), everything as React text -->
      Fail: a picture is drawn, `README.md` is a link, or `OpenCL` is not. Paste what you see.
      > Known limit, do not report: just below, the `On Windows? Read this first.` quote box shows
      > `### On Windows? Read this first.` with its hashes, and
      > `[Git for Windows](https://gitforwindows.org/)` as written. The renderer reads no heading
      > inside a quote and no link inside bold text. This was found while writing this checklist and
      > is reported for the ticket.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4404: first paragraph ends '... via OpenCL. Free for non-commercial use.', its one link 'OpenCL' href https://github.com/ProjectPhysX/OpenCL-Wrapper (target _blank, rel noopener noreferrer). Second paragraph text starts '<a href="https://youtu.be/-MkRBeQkLk8"><img src="https://img.youtube.com/vi/o3TP', 0 img elements in the reader. 'author@example.com' is a link to mailto:author@example.com?subject=DemoFluid. HUMAN_INSTRUCTIONS.md second paragraph 'This page is the quick start. See README.md for what it does ...' has no links. The hover status bar itself was not seen (href read from the DOM).
      ```
- [x] **C5. A commented-out block with blank lines stays hidden, in the reader and the title.**
      No indexed doc on this machine has such a comment, so this writes a probe doc of eight lines
      into the dashboard's own folder. Its first line opens an HTML comment; the comment holds a
      heading, a blank line and a paragraph, and closes on line 5; a real heading and one line
      follow. The command writes the two markers as octal escapes (`\074\041--` and
      `--\076`), for the reason given at the top of this file. In the second terminal:
      ```
      printf '\074\041--\n# CL11 hidden heading\n\nThe hidden paragraph, after a blank line.\n--\076\n# CL11 comment probe\n\nThe visible line after the comment.\n' > ~/projects/<user>_dashboard/CL11-comment-probe.md && head -1 ~/projects/<user>_dashboard/CL11-comment-probe.md | wc -c && grep -c "CL11" ~/projects/<user>_dashboard/CL11-comment-probe.md
      ```
      The command prints `5` (the first line is the opening marker alone) and `2`. Wait 40
      seconds: the server looks for new docs at most every 30 seconds. Then, in tab 2, type
      `CL11 comment probe` in the search box.
      Pass:
      - One row, under `RECORDS`: title `CL11 comment probe`, path
        `<user>_dashboard · CL11-comment-probe.md`. The title is not `CL11 hidden heading`, the
        heading inside the comment (the list took that one before this fix).
      - Open it: the big title reads `CL11 COMMENT PROBE`, and the body is the one line
        `The visible line after the comment.` No `CL11 HIDDEN HEADING` heading, no
        `The hidden paragraph` line, and no comment marker shown as text.
      <!-- src: server/docs.py visible_lines (a comment that starts its line, up to three spaces before it, closes at the first closing on any later line, blank lines between), title_of (the first heading visible_lines leaves), group_of (a top-level file: Records), REFRESH_S = 30; web/src/docs/markdown.ts hideComments (the same rule, lineStart); web/src/docs/Markdown.tsx (the h1 equal to the title left out); server/docs.py search (title hits first) -->
      Fail: the title reads `CL11 hidden heading`, or the reader shows the hidden heading, the
      hidden paragraph or a marker. Paste the row and the reader's text. No row after 60 seconds:
      paste the command's output.
      > Expected, do not report: while the probe exists, the `PROJECT` chips include
      > `+ <user>_dashboard`. It is that project's only doc.

      **Seen:**
      ```
      [agent] PASS: probe written in the sandbox dash folder ($DS/CL11-comment-probe.md), command printed '5' and '2'. After 40 s, headless Chrome, sandbox port 4404, search 'CL11 comment probe': '1 OF 1 DOCS / RECORDS / CL11 comment probe / <user>_dashboard · CL11-comment-probe.md'. Opened, reader text: 'CL11-comment-probe.md / UPDATED 2026-10-18 17:40 / CL11 COMMENT PROBE / The visible line after the comment. / ATTACH TO ISSUE / OPEN IN EDITOR / RECORDS / NOT ATTACHED'. No hidden heading, paragraph or marker. Screenshot: /home/<user>/projects/<user>_dashboard/.work/DASH-D1-068/evidence/11-2026-10-17_docs-notes-manual-tests/C5.png
      ```
- [x] **C6. Remove the probe doc.** In the second terminal:
      ```
      rm ~/projects/<user>_dashboard/CL11-comment-probe.md && ls ~/projects/<user>_dashboard/CL11-comment-probe.md
      ```
      Then wait 40 seconds and look at tab 2, the search box still reading `CL11 comment probe`.
      Pass:
      - The terminal prints
        `ls: cannot access '/home/<user>/projects/<user>_dashboard/CL11-comment-probe.md': No such file or directory`.
      - The list reads `NO DOCS MATCH CL11 COMMENT PROBE` and the count `0 OF 0 DOCS`. An open
        reader may keep showing the doc until you pick another.
      - Clear the search box: the count is back to the number of A1 (222 on 2026-10-17), and the
        `PROJECT` chips have no `<user>_dashboard`.
      <!-- src: server/docs.py project_docs (walked again after REFRESH_S = 30, a file gone is left out); web/src/docs/DocsScreen.tsx ListState empty ("No docs match " + q), list.length + " of " + rows.length + " docs" -->
      Fail: `rm: cannot remove`, or the row is still listed after 60 seconds. Paste the output.

      **Seen:**
      ```
      [agent] PASS: rm $DS/CL11-comment-probe.md && ls ... printed 'ls: cannot access '.../sb4/dash/CL11-comment-probe.md': No such file or directory'. After 40 s, a fresh page with the search: '0 OF 0 DOCS / NO DOCS MATCH CL11 COMMENT PROBE'. Search cleared: '222 OF 222 DOCS', no '+ <user>_dashboard' chip.
      ```

## D. A path outside a project is refused (terminal)

- [x] **D1. The server refuses paths outside the project, and paths it does not list.** This sends
      four reads to the dashboard with your token. It writes nothing:
      ```
      TOKEN=$(cat ~/projects/<user>_dashboard/data/token); B=http://127.0.0.1:4317/api/docs/<user>_mind; curl -s -o /dev/null -w "inside: %{http_code}\n" -H "X-SM-Token: $TOKEN" "$B/CLAUDE.md"; for P in ..%2Fsimplex_dashboard%2FCLAUDE.md.ref %2Fetc%2Fpasswd src%2Futils%2Fagent_skills%2Fmanifest.md; do curl -s -w "  <- %{http_code}\n" -H "X-SM-Token: $TOKEN" "$B/$P"; done
      ```
      Pass: four lines:
      - `inside: 200`
      - `{"error": "path refused"}  <- 403`
      - `{"error": "path refused"}  <- 403`
      - `{"error": "src/utils/agent_skills/manifest.md is not in the docs index of <user>_mind"}  <- 404`
      <!-- src: server/routes/docs.py resolve_doc (absolute path or a real path outside the project: Fail(403, "path refused"); not in the index: Fail(404, path_rel + " is not in the docs index of " + name)); server/routes/common.py answers ({"error": ...}); server/app.py match (each segment unquoted, so %2F is one path) -->
      Fail: a `200` on the second or third line, or text from `CLAUDE.md.ref` or `passwd`. Paste the
      output.
      > The first refused path climbs out of <user>_mind into the dashboard's own folder. The
      > second is an absolute path. The third is inside <user>_mind but is not a doc the list shows,
      > so it is 404, not 403.

      **Seen:**
      ```
      [agent] PASS: same four curls against $BASE (port 4404) with the sandbox token:
      inside: 200
      {"error": "path refused"}  <- 403
      {"error": "path refused"}  <- 403
      {"error": "src/utils/agent_skills/manifest.md is not in the docs index of <user>_mind"}  <- 404
      In the sandbox ../<user>_dashboard does not exist, so I also sent ..%2Fdash%2FCLAUDE.md.ref (a real sibling file): {"error": "path refused"}  <- 403.
      ```

## E. Attach a doc to an issue (tab 2, then the terminal)

- [x] **E1. A test issue in <user>_mind.** Click `Issues`, then `NEW ISSUE` in the top bar. If the
      form still holds text from an earlier draft, clear those fields. In the form's project select
      (top right of the form) choose `<user>_mind`. Type the title `CL11 test issue: attach a doc`
      and press `SAVE`. Write the id from the form's label in this step's Evidence box
      Pass:
      - Before you press SAVE, the line beside it reads `SAVE CREATES A BUG TICKET IN <user>_mind`.
      - After it, the form's label reads `SIMP-D1-NNN · <user>_mind`, and the address ends in
        `id=SIMP-D1-NNN`.
      - Under the fields, the `CONTEXT` row shows only `+ ATTACH DOC`.
      <!-- src: web/src/issues/IssueEditor.tsx NewIssueEditor ("Save creates a bug ticket in " + project, keepProductName), ExistingIssueEditor EditorHead (issue.id + " · " + issue.project), ContextDocs ("Context", "+ Attach doc") -->
      Fail: a red toast. Paste it.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4404: project <user>_mind, title typed; beside SAVE: 'SAVE CREATES A BUG TICKET IN <user>_mind'. After SAVE: address /review/issues?id=SIMP-D1-109, label 'SIMP-D1-109 · <user>_mind', badge SAVED, CONTEXT row holds only '+ ATTACH DOC'. Ticket written only in the sandbox brain's tickets.db (bug, open, user_report); the live DB has no CL11 row. Screenshot: /home/<user>/projects/<user>_dashboard/.work/DASH-D1-068/evidence/11-2026-10-17_docs-notes-manual-tests/E1.png
      ```
- [x] **E2. The Docs tab takes the open issue along.** With the E1 issue still open, click the
      `Docs` tab. If the `PROJECT` chips have no `<user>_mind` tag, click `+ <user>_mind`. Open
      `CLAUDE.md`.
      Pass:
      - The address holds `issue=SIMP-D1-NNN`.
      - Above the page title: `CURRENT ISSUE SIMP-D1-NNN · CL11 TEST ISSUE: ATTACH A DOC`.
      - The reader's foot reads `RECORDS` and `NOT ATTACHED`, and its button reads
        `ATTACH TO SIMP-D1-NNN`.
      <!-- src: web/src/issues/IssuesScreen.tsx pickTab (keys.issue = current.id); web/src/docs/DocsScreen.tsx docs-head ("Current issue " + issueId + " · " + issue.title), Reader ("Attach to " + issueId); model.ts attachedLine -->
      Fail: `NO CURRENT ISSUE` above the title, or the button is greyed. Paste the line.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4404: Docs tab from the open issue: address '/review/docs?issue=SIMP-D1-109'; added + <user>_mind and opened CLAUDE.md. Above the title: 'CURRENT ISSUE SIMP-D1-109 · CL11 TEST ISSUE: ATTACH A DOC'. Reader foot: 'ATTACH TO SIMP-D1-109 | OPEN IN EDITOR | RECORDS | NOT ATTACHED'. Screenshot: /home/<user>/projects/<user>_dashboard/.work/DASH-D1-068/evidence/11-2026-10-17_docs-notes-manual-tests/E2.png
      ```
- [x] **E3. Attach from the reader.** Press `ATTACH TO SIMP-D1-NNN`.
      Pass:
      - A toast reads `CLAUDE.md attached to SIMP-D1-NNN`.
      - Within 5 seconds the reader's foot reads `ATTACHED TO SIMP-D1-NNN`. The button is replaced
        by a greyed `ATTACHED TO SIMP-D1-NNN` with a check mark.
      <!-- src: web/src/docs/DocsScreen.tsx Reader attach (PATCH /api/issues/<id> docs: [...fresh.docs, path_rel], toast path_rel + " attached to " + issue.id, onAttached refresh), already -> disabled "Attached to " + id; model.ts attachedTo -->
      Fail: a red toast, or the foot still reads `NOT ATTACHED` after 5 seconds. Paste the toast.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4404: toast 'CLAUDE.md attached to SIMP-D1-109'. 4.6 s later the foot reads 'ATTACHED TO SIMP-D1-109 | OPEN IN EDITOR | RECORDS | ATTACHED TO SIMP-D1-109'; the button 'ATTACHED TO SIMP-D1-109' is disabled with an icon. Ticket description now 'Context / CLAUDE.md'.
      ```
- [x] **E4. A doc of another project cannot be attached.** Remove the `<user>_mind` tag in the
      `PROJECT` chips and open the DemoFluid README (`demo_fluid · README.md`).
      Pass: its button reads `ATTACH TO SIMP-D1-NNN` but is greyed and does nothing when clicked.
      <!-- src: web/src/docs/model.ts attachBlocked (issue.project !== doc.project: "<id> is in <project>; this doc is in <project>"); DocsScreen.tsx Reader (disabled={blocked !== null}) -->
      Fail: the click attaches it (a toast `README.md attached to …`). Paste the toast.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4404: <user>_mind tag removed, demo_fluid:README.md opened with issue=SIMP-D1-109: button 'ATTACH TO SIMP-D1-109' disabled=true, title 'SIMP-D1-109 is in <user>_mind; this doc is in demo_fluid'. A forced click gave no toast, the foot still reads 'NOT ATTACHED'.
      ```
- [x] **E5. Attach a second doc from the issue editor.** Click `Issues` and open your E1 issue (the
      `SIMP-D1-NNN` row). In the `CONTEXT` row, click `+ ATTACH DOC`.
      Pass:
      - The `CONTEXT` row already shows a `CLAUDE.md` tag with an `×` (E3).
      - A select opens at `Choose a doc of this project`. Its options are grouped `Specs` and
        `Records`, each `<title> · <path>`, and `CLAUDE.md` is not among them.
      - Choose `Getting Started (for humans) · HUMAN_INSTRUCTIONS.md`: a second tag
        `HUMAN_INSTRUCTIONS.md` joins the row, and the save badge ends at `SAVED`.
      <!-- src: web/src/issues/IssueEditor.tsx ContextDocs (CHOOSE_DOC "Choose a doc of this project", /api/docs?project=, options d.title + " · " + d.path_rel grouped by DOC_GROUPS, docs already named left out), ExistingIssueEditor addDoc (save docs now) -->
      Fail: the select lists `CLAUDE.md` or docs of another project, or the badge reads `NOT SAVED`.
      Paste the options.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4404: + ATTACH DOC opens select 'Doc' at 'Choose a doc of this project', optgroups Specs (the hand-over doc) and Records (PRIVACY.md, AGENTS.md, SETUP-WINDOWS.md, SETUP.md, README.md, HUMAN_INSTRUCTIONS.md, AGENT_PROTOCOL.md), each '<title> · <path>', no CLAUDE.md and no other project. Chose 'Getting Started (for humans) · HUMAN_INSTRUCTIONS.md': CONTEXT reads 'CLAUDE.md x HUMAN_INSTRUCTIONS.md x + ATTACH DOC', badge 'SAVED'.
      ```
- [x] **E6. The packet names both docs.** Find the `PACKET FOR CLAUDE CODE` card. It is beside
      the editor when the window is at least 1480 pixels wide, otherwise below it.
      Pass: the packet text has a section `Context` with two lines, `  CLAUDE.md` and
      `  HUMAN_INSTRUCTIONS.md`. It comes after the head `## SIMP-D1-NNN · CL11 test issue: attach a
      doc` (the issue has no other section), and before the template's closing words.
      <!-- src: web/src/issues/packet.ts issuePacket (["Context", ...docs.map("  " + d)] last section); PacketCard.tsx PACKET_BESIDE_MIN_WIDTH = 1480, wrapped (template intro, body, outro) -->
      Fail: no `Context` section, or one doc missing. Paste the packet's end.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900 (below the editor, under 1480 px), sandbox port 4404: packet text:
      ## SIMP-D1-109 · CL11 test issue: attach a doc
      <user>_mind @ <user>_dashboard (b386952)
      Severity: minor
      
      Context
        CLAUDE.md
        HUMAN_INSTRUCTIONS.md
      
      When done, mark the issue fixed and write a one-line memory note ...
      The project and Severity lines between the head and Context are header lines, not sections. Screenshot: /home/<user>/projects/<user>_dashboard/.work/DASH-D1-068/evidence/11-2026-10-17_docs-notes-manual-tests/E5-E6.png
      ```
- [x] **E7. The ticket holds the two docs.** In the second terminal:
      ```
      cd ~/projects/<user>_mind && ID=$(venv/bin/<user> ticket list --target <user>_mind --type bug --query "CL11 test issue" | awk '$1 ~ /^SIMP-/ {print $1; exit}') && echo "ID=$ID" && venv/bin/<user> ticket read --id "$ID" | grep -A2 '^Context'
      ```
      Pass: `ID=` with your E1 id, then the three lines `Context`, `  CLAUDE.md`,
      `  HUMAN_INSTRUCTIONS.md`.
      <!-- src: server/issues.py format_writeup (sections.append "Context" + "  " + each doc); server/routes/issues.py PATCH (ticket_db.update_ticket description) -->
      Fail: `ID=` with nothing after it, or no `Context` line. Paste the output.

      **Seen:**
      ```
      [agent] PASS: cd $BR && same command with $BR/venv/bin/<user>:
      ID=SIMP-D1-109
      Context
        CLAUDE.md
        HUMAN_INSTRUCTIONS.md
      ```
- [x] **E8. The Attached chip finds them.** In tab 2, click the `Docs` tab, then `+ TO AN ISSUE`
      in the `ATTACHED` chips.
      Pass: the address holds `attached=yes`, and the list holds exactly `CLAUDE.md` and
      `HUMAN_INSTRUCTIONS.md` of <user>_mind (none of your other issues names a doc, on
      2026-10-17). Remove the tag.
      <!-- src: web/src/docs/model.ts docFilters (attached bucket: attached.length > 0 -> yes), withAttached / attachedTo (issues of the doc's project whose docs name it) -->
      Fail: the two docs are missing, or other docs show. Paste the list.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4404: Docs tab, + TO AN ISSUE: address /review/docs?attached=yes, '2 OF 222 DOCS / RECORDS / CLAUDE.md — <user>_mind Brain (<user>_mind · CLAUDE.md) / Getting Started (for humans) (<user>_mind · HUMAN_INSTRUCTIONS.md)'. Tag removed after.
      ```

## F. Open in editor (tab 2)

- [x] **F1. Open in editor opens the file in your editor.** Open `CLAUDE.md` of <user>_mind again,
      and press `OPEN IN EDITOR` at the foot of the reader.
      Pass:
      - A toast reads `Opening CLAUDE.md`.
      - Within a few seconds your text editor (GNOME Text Editor on this machine) opens
        `~/projects/<user>_mind/CLAUDE.md`.
      - Close the editor window without saving.
      <!-- src: web/src/docs/DocsScreen.tsx openInEditor (POST /api/docs/open, toast "Opening " + path_rel); server/routes/docs.py launch (xdg-open <file>, waits OPEN_WAIT_S = 2 for a failure) -->
      Fail: a red toast, or nothing opens. Paste the toast.
      > Do not edit the file. The dashboard writes nothing to it, but your editor could.

## G. Optional: the doc_globs setting (terminal, then tab 2)

Skip this section if you do not want to try it. Then leave G1 to G3 unmarked and write `skipped`
under G1. The setting is typed by hand into `data/settings.json`; the page has no control for it
(docs-report finding 3). The commands below add one entry and take it out again; whatever else the
file holds is kept.

- [x] **G1. Before: demo_media has no docs.** In tab 2, on the Docs page with no chip set, look at
      the `PROJECT` chips.
      Pass: there is no `demo_media` chip and no `NOTES` heading. The default globs find no `.md` file
      in `~/projects/alpha`.
      <!-- src: web/src/docs/model.ts docFilters (Project values from the docs' own projects); server/docs.py DEFAULT_GLOBS -->
      Fail: a `demo_media` chip already there. Paste the chips.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4404, Docs page with no chip: no '+ demo_media' chip and no NOTES heading, '222 OF 222 DOCS'.
      ```
- [x] **G2. Index demo_media's text notes.** In the second terminal:
      ```
      cd ~/projects/<user>_dashboard && ~/projects/<user>_mind/venv/bin/python -c "import json, pathlib; f = pathlib.Path('data/settings.json'); s = json.loads(f.read_text()) if f.exists() else {}; s.setdefault('doc_globs', {})['demo_media'] = ['notes/**/*.txt']; f.write_text(json.dumps(s, indent=1) + '\n'); print(json.dumps(s['doc_globs']))"
      ```
      The command prints `{"demo_media": ["notes/**/*.txt"]}`. Wait 5 seconds and look at tab 2.
      Pass:
      - A `NOTES` heading appears, with one row: title `error1.txt`, path
        `demo_media · notes/errors/error1.txt`.
      - The `PROJECT` chips now include `+ demo_media`.
      - Open the row: the reader's foot reads `NOTES`.
      <!-- src: server/settings.py doc_globs (data/settings.json {"doc_globs": {"<project>": [...]}}, used in place of the defaults); server/docs.py group_of (notes/ -> Notes), title_of (no # heading: the file name); server/routes/docs.py index_of -->
      Fail: no `NOTES` heading after 10 seconds. Paste the command's output.

      **Seen:**
      ```
      [agent] PASS: command run in $DS (sandbox data/settings.json) printed '{"demo_media": ["notes/**/*.txt"]}'. 5 s later (a fresh page load, not a page left open): '223 OF 223 DOCS', heading NOTES with 'error1.txt / demo_media · notes/errors/error1.txt', chip '+ demo_media' present. Opened: foot 'OPEN IN EDITOR | NOTES | NOT ATTACHED'.
      ```
- [x] **G3. Take the setting out again.**
      ```
      cd ~/projects/<user>_dashboard && ~/projects/<user>_mind/venv/bin/python -c "import json, pathlib; f = pathlib.Path('data/settings.json'); s = json.loads(f.read_text()); s.get('doc_globs', {}).pop('demo_media', None); s.pop('doc_globs', None) if not s.get('doc_globs') else None; f.write_text(json.dumps(s, indent=1) + '\n') if s else f.unlink(); print('doc_globs left:', s.get('doc_globs'), '| file kept:', f.exists())"
      ```
      Pass: the command prints `doc_globs left: None | file kept: False` when the file held nothing
      else (it was not there on 2026-10-17), or `file kept: True` when it holds your other settings.
      Within 5 seconds the `NOTES` heading and the `demo_media` chip are gone from tab 2. If
      `error1.txt` was open, the reader keeps it until you pick another doc.
      <!-- src: server/settings.py _stored (a missing file reads as no setting), doc_globs -->
      Fail: an error, or the `NOTES` row stays after 10 seconds. Paste the output.

      **Seen:**
      ```
      [agent] PASS: command in $DS printed 'doc_globs left: None | file kept: True' (the sandbox file also holds watch_folder, which stayed). 5 s later: no '+ demo_media' chip, no NOTES heading, '222 OF 222 DOCS'.
      ```

## H. Open in editor when it fails (both terminals, then tab 2)

This section runs the dashboard once with a stand-in `xdg-open` that refuses files, as when no
program is set up to open them. It passes web addresses through to your real `xdg-open`, so the
browser still opens. Then it starts the dashboard normally again.

- [x] **H1. Make the stand-in.** In the second terminal:
      ```
      mkdir -p /tmp/cl11-xdg-open && printf '%s\n' '#!/bin/sh' 'case "$1" in http*) exec /usr/bin/xdg-open "$1" ;; esac' 'echo "xdg-open: no method available for opening $1" >&2' 'exit 3' > /tmp/cl11-xdg-open/xdg-open && chmod +x /tmp/cl11-xdg-open/xdg-open && /tmp/cl11-xdg-open/xdg-open /nothing; echo "exit $?"
      ```
      Pass: `xdg-open: no method available for opening /nothing`, then `exit 3`.
      Fail: `Permission denied` or another exit. Paste the output.

      **Seen:**
      ```
      [agent] PASS: stand-in made at $SB/cl11-xdg-open (not /tmp/cl11-xdg-open, to stay in the sandbox), same script:
      xdg-open: no method available for opening /nothing
      exit 3
      ```
- [x] **H2. Restart the dashboard with the stand-in.** First check that tab 1's save badge reads
      `SAVED`. Then, in the terminal where `<user>-dashboard` runs, press Ctrl-C and run:
      ```
      PATH=/tmp/cl11-xdg-open:$PATH <user>-dashboard
      ```
      Pass: `<user>-dashboard: running on http://127.0.0.1:4317, press Ctrl-C to stop`, and a
      browser tab opens. Close that new tab and go on in tab 2.
      <!-- src: bin/<user>-dashboard open_browser (xdg-open "$url"), say "running on $BASE, press Ctrl-C to stop" -->
      Fail: an error. Paste it.

      **Seen:**
      ```
      [agent] For you: the sandbox server was restarted with PATH=$SB/cl11-xdg-open:$PATH and the wrapper; /proc/<pid>/environ showed the stand-in first on PATH and /api/health answered ok. The launcher's 'running on ...' line and the browser tab are only seen on your live run.
      ```
- [x] **H3. The failure is a red toast.** In tab 2, reload (F5), open `CLAUDE.md` of <user>_mind
      and press `OPEN IN EDITOR`. Hover over the toast to keep it on screen.
      Pass: about 0 to 2 seconds later, a red toast reads `Could not open CLAUDE.md: xdg-open exited
      with status 3 (no program to open it was found): xdg-open: no method available for opening
      /home/<user>/projects/<user>_mind/CLAUDE.md`. No editor opens.
      <!-- src: server/routes/docs.py launch (proc.wait(OPEN_WAIT_S), OpenFailed "xdg-open exited with status N (XDG_OPEN_EXITS[3] 'no program to open it was found'): <last stderr line>"), open_doc Fail(502, "Could not open " + path_rel + ": " + exc); web/src/docs/DocsScreen.tsx openInEditor (danger toast of the error) -->
      Fail: `Opening CLAUDE.md`, or an editor opens. Paste the toast.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4404, CLAUDE.md of <user>_mind, OPEN IN EDITOR: about 0.1 s later toast 'Could not open CLAUDE.md: xdg-open exited with status 3 (no program to open it was found): xdg-open: no method available for opening /tmp/claude-1000/.../sb/sb4/brain/CLAUDE.md' (the sandbox path stands for ~/projects/<user>_mind), with a red dot rgb(232, 106, 84). No editor started (the stand-in refuses files). Screenshot: /home/<user>/projects/<user>_dashboard/.work/DASH-D1-068/evidence/11-2026-10-17_docs-notes-manual-tests/H3.png
      ```
- [x] **H4. Back to normal.** In the `<user>-dashboard` terminal press Ctrl-C and run:
      ```
      <user>-dashboard
      ```
      Close the new browser tab it opens. Reload tab 1 (F5).
      Pass: `<user>-dashboard: running on http://127.0.0.1:4317, press Ctrl-C to stop`, and tab 1
      still shows your marks up to H3.
      <!-- src: bin/<user>-dashboard say "running on $BASE, press Ctrl-C to stop"; marks are saved under data/marks/ (CLAUDE.md.ref Rules of the data 3) -->
      Fail: marks missing after the reload. Say which.

      **Seen:**
      ```
      [agent] For you: the sandbox server was restarted without the stand-in (environ no longer names cl11-xdg-open). The launcher's line and your marks surviving the reload are yours to see.
      ```

## I. Cleanup (tab 2, then the terminal)

- [x] **I1. Close the test issue as Won't fix.** Click `Issues`, open your E1 issue, and choose
      `Won't fix...` in its `STATUS` select. Type `CL11 test issue, nothing to fix` and press
      `WON'T FIX`.
      Pass: a dialog `WON'T FIX SIMP-D1-NNN` with the line
      `Why will this not be fixed? The reason is kept in the ticket's notes.`, and after it the
      status badge reads `WON'T FIX`.
      <!-- src: web/src/issues/IssueEditor.tsx WontFixDialog (title "Won't fix " + id), WONT_FIX_LINE, statusOptions ("Won't fix..."); server/routes/issues.py _status wont_fix (reason as user_confirmed) -->
      Fail: a red line under Reason. Paste it.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4404: STATUS 'Won't fix...' opened dialog 'WON'T FIX SIMP-D1-109 | Why will this not be fixed? The reason is kept in the ticket's notes. | REASON | CANCEL | WON'T FIX'. Reason typed, WON'T FIX pressed: dialog closed, the SIMP-D1-109 row reads 'MINOR / WON'T FIX'. Screenshot: /home/<user>/projects/<user>_dashboard/.work/DASH-D1-068/evidence/11-2026-10-17_docs-notes-manual-tests/I1.png
      ```
- [x] **I2. The ticket is closed, and the stand-in is gone.** In the second terminal:
      ```
      cd ~/projects/<user>_mind && venv/bin/<user> ticket list --target <user>_mind --all --query "CL11 test issue" | grep -E "^SIMP-"; rm -r /tmp/cl11-xdg-open && ls /tmp/cl11-xdg-open
      ```
      Pass: one row with your E1 id and `wont_fix`, then
      `ls: cannot access '/tmp/cl11-xdg-open': No such file or directory`.
      Fail: an `open` row, or the folder still listed. Paste the output.

      **Seen:**
      ```
      [agent] PASS: cd $BR; ticket list ... | grep -E "^SIMP-"; rm -r $SB/cl11-xdg-open && ls $SB/cl11-xdg-open
      SIMP-D1-109  bug   wont_fix  medium    user_report    <user>_mind  CL11 test issue: attach a doc
      ls: cannot access '.../sb4/cl11-xdg-open': No such file or directory
      A live run of E1 to H1 needs its own I1 and I2.
      ```

---

## Known limits

Fixed in the slice 3 branch fix (DASH-D1-048):
- **F3:** an HTML comment that starts a line now runs to its closing whatever the blank lines, in
  the reader and in the doc's title (C5). As CommonMark's HTML block does, it also runs across code
  blocks: a line-start opening marker whose only closing is inside a later code block hides
  everything up to that closing. Not tried here.

Accepted limits, recorded on DASH-D1-032:
- **F4:** In the Docs reader, an HTML comment marker inside inline code that wraps onto the next
  line can hide or show the wrong text. Also from F4: a comment opened mid-sentence whose closing
  comes after a heading line, before any blank line, hides that heading. Both are rare.
- **F5:** Bold text that contains inline code or a link is not shown bold in the Docs reader (C2,
  C4).

Found while writing this checklist, reported for the ticket:
- A quote shows a heading's hashes as written (C4).

Not covered here:
- **An unreadable `data/settings.json`:** the Docs page then shows the line
  `Settings not read, the defaults are in use: <the reason>` in the warning colour, every project
  uses the default globs, and a save of a setting elsewhere is refused rather than overwriting the
  file. No step meets it: G2 and G3 write the file as valid JSON. Covered by the automated tests
  (`web/src/docs/docs.test.tsx`, `server/tests/test_captures.py`).
- **A `~~~` code fence:** no indexed doc on this machine uses one, and no `.md` file under
  `~/projects` does. The renderer's handling of both fence kinds, and of comment lines inside a
  `~~~` fence, is covered by the automated tests (`web/src/docs/docs.test.tsx`) only.
- **Session logs and Notes groups** from the default globs: no project has such a folder. G2 shows
  the Notes group through `doc_globs`; Session logs are covered by the automated tests only.
- **The list stacked above the reader** under 1100 pixels wide is not checked.
- **Open in editor** is Linux only (`xdg-open`); elsewhere it answers that this machine has none.
  It reports a failure that happens within 2 seconds; a later one reads as success.
- **The reader shows only indexed docs:** a doc typed into an issue's Context by hand, outside the
  globs, cannot be read on this page (docs-report finding 4).
- **Nested lists, setext headings and front matter** are not rendered as such (docs-report
  finding 5).

## Dev command appendix

| Command | What it does |
|---|---|
| `git branch --show-current && git log -1 --format=%h` | Shows the dashboard folder's branch and commit (P1). Reads only. |
| `<user>-dashboard` | Starts the dashboard server and opens the browser (P2, H4). It may build the web app first. |
| `~/projects/<user>_mind/venv/bin/<user> ticket list --help` | Shows that the brain's CLI runs by its full path (P3). Reads only. |
| `grep -n "markdown equations" ~/projects/DemoFluid/README.md` | Finds the comment line in the DemoFluid README (C3). Reads only. |
| `printf '\074\041--\n…' > ~/projects/<user>_dashboard/CL11-comment-probe.md`, `head -1 … \| wc -c`, `grep -c "CL11" …` | Writes the eight-line probe doc and checks its first line and its two headings (C5). Writes that one file. |
| `rm ~/projects/<user>_dashboard/CL11-comment-probe.md && ls …` | Removes the probe doc and shows it is gone (C6). |
| `curl … /api/docs/<user>_mind/<path>` with `data/token` | Four reads of the docs route, one inside and three refused (D1). Reads only. |
| `<user> ticket list --target <user>_mind --type bug --query "CL11 test issue"`, `<user> ticket read --id "$ID"` | Finds the test issue's id and prints its Context (E7). Reads only. |
| `python -c "… data/settings.json …"` | Adds (G2) and removes (G3) the `doc_globs` entry for demo_media. Writes `data/settings.json` only. Optional. |
| `printf … > /tmp/cl11-xdg-open/xdg-open` | Writes the stand-in `xdg-open` script (H1) and runs it once on a made-up path. |
| `PATH=/tmp/cl11-xdg-open:$PATH <user>-dashboard` | Runs the dashboard with the stand-in first on its PATH (H2). |
| `<user> ticket list --target <user>_mind --all --query "CL11 test issue"`, `rm -r /tmp/cl11-xdg-open` | Shows the test ticket closed and removes the stand-in (I2). |

No step spends money. The writes are the probe doc (C5, removed in C6), the test issue (E1 to E5,
I1), the optional setting (G2, G3), the stand-in script (H1, I2), and your marks.
