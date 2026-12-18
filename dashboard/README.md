# simplex_mind dashboard

A local browser dashboard for working with AI coding agents over the simplex_mind brain: its tickets,
memory, manual-test checklists and conversation history. It keeps no store of its own; it is a
window onto the data simplex_mind already has, served on `127.0.0.1` only.

It is part of the simplex_mind repo, in its `dashboard/` folder (it was the separate repo
simplex_dashboard until 2026-12-05). Its rules for agents are in `docs/rules/650-dashboard.md`.

## Install on another computer

**Prerequisites**

- simplex_mind cloned, on `develop`, with its venv made (simplex_mind's SETUP.md, or SETUP-WINDOWS.md
  on Windows). The dashboard runs on that venv's Python; it installs nothing into it.
- Windows: Git Bash (simplex_mind needs it already). Run every command below in Git Bash.
- Node is not needed: the built web app is committed. Node 22 is only needed to change the web app.

**Linux, macOS and Windows (Git Bash): the same two commands, in the simplex_mind checkout**

```bash
dashboard/bin/install
simplex-dashboard
```

**Moving from the old separate clone** (`~/projects/simplex_dashboard`): stop its server (Ctrl-C in its
terminal), then run the two commands above. `bin/install` replaces the old `simplex-dashboard` command;
the first start copies the old clone's `data/` (marks, captures, settings, the token) into `dashboard/data/`
without overwriting anything, so nothing marked there is lost. The old clone itself is left as it is.

`bin/install` puts the command in `~/.local/bin` (a symlink, Linux and macOS) or `~/bin` (a small
wrapper script, Git Bash). It prints:

```
simplex-dashboard is installed in /home/you/.local/bin
```

When that folder is not on your PATH it also prints the one line to add to `~/.bashrc` (`~/.zshrc`
on macOS), for example `export PATH="$HOME/.local/bin:$PATH"`; add it and open a new terminal.
Running `bin/install` again is harmless.

`simplex-dashboard` starts the server and opens your browser already linked. Success looks like:

```
simplex_dashboard: http://127.0.0.1:4317/#token=...
simplex-dashboard: running on http://127.0.0.1:4317, press Ctrl-C to stop
```

The server stays in that terminal; Ctrl-C stops it. Running `simplex-dashboard` while it is already
running just opens the browser again.

**Settings**

- The dashboard always runs on the simplex_mind checkout it sits in; `SIMPLEX_MIND_ROOT` is no
  longer read.
- `SIMPLEX_DASHBOARD_PORT=4320 simplex-dashboard` for another port than 4317.

**Known limits off Linux**

- Delete on the Captures screen (moving a screenshot to the system trash) works on Linux only; on
  macOS and Windows it refuses (DASH-D1-071).
- The screenshot folder watched by default is `~/Desktop` on macOS and `~/Pictures/Screenshots` on
  Windows; change it on the Captures screen if yours is elsewhere.

**Changing the web app**

With Node 22 installed, `simplex-dashboard` rebuilds `web/dist` itself whenever the sources differ
from the build (`web/dist/.source-hash`). Without Node it serves the committed build as it is and
says so when that build is older than the sources.
