# Agent Office — origin and changes

The page in this folder is a trimmed, patched copy of **Claude-Office** by W17ANT.

- Upstream: `W17ant/Claude-Office`, `main` at commit `291e7608`
- Copied from: `simplex5/Claude-Office`, a private copy of that repository, at commit
  `98df193` (whose parent is `291e7608`)
- Licence: MIT — see `LICENSE` (upstream's text, unchanged, copyright W17ANT)

## Bundled third-party work

| What | Licence | Text |
|------|---------|------|
| JetBrains Mono font (`@fontsource/jetbrains-mono`) | SIL Open Font License 1.1 | `licenses/jetbrains-mono-OFL.txt` |
| React, React DOM, Scheduler (inside `dist/assets/*.js`) | MIT | `licenses/react-MIT.txt` |

## Removed

- The "The Office" TV-series theme: its sprites (`public/sprites/office/**`), room
  backgrounds (`public/rooms/*-dm.png`), casting table, themed chat lines and events,
  the `/the-office` command and the theme switch. `src/theme.ts` is gone; one look remains.
- The upstream author's avatar sprites (`Me-1-*`), `Helper.png`, `TEMPLATE.png`.
- The two energy-drink brand images in `sprites/effects/` and the code that showed them.
- The loose character PNGs in `public/sprites/` (old duplicates nothing requested) and
  their eight `char-*` entries in `src/assets.ts`.
- Electron packaging, the Node server (`server/`), the hook and helper scripts
  (`hooks/`, `scripts/`), the optional `office.config.json`.
- The ten rooms that were defined but never drawn (`src/rooms.ts` keeps `main-office`).
- Handlers for server messages that are no longer sent: chat, typing, reactions,
  read receipts, MCP calls. The MCP-server pseudo-roles.
- Every line of invented text: the random events' announcements and the replies they put
  in characters' mouths, the events that were nothing but text (deploys, "build broken",
  and the like), the boss's replies to finished work, the "clocked in" and break lines,
  the lines posted when a piece of furniture is clicked, the random status and result
  wording. The activity log now carries only what the server reports.
- Picking an icon from words in a status or task ("fire", "pizza", "deploy", "ultra" …).
- The Press Start 2P font (loaded upstream, used by no rule) and two effect images that
  nothing requested (`build-failed.png`, `github-pr-merge.png`).
- Console logging of every path computation and of walking.

## Changed

- The page talks only to its own origin, through one endpoint: `GET /events`
  (Server-Sent Events) instead of a WebSocket on another port. No other request leaves
  the page; the fonts are bundled instead of loaded from Google Fonts.
- A `snapshot` message reconciles the office: listed agents walk in, agents no longer
  listed walk out.
- A status update changes an agent's status text only, never its state.
- Random "everyone move" events no longer pull back an agent that is leaving.
- When every desk is taken a new agent waits in a queue (shown as `+N waiting`) and is
  seated when a desk frees, instead of being dropped.
- Each character has a small label: its role and, under it, what it is doing right now
  (the latest status the server reported). The task is the label's tooltip.
- Random office events remain as silent ambience only: characters walk to the door, a
  desk or the printer and back. No text, no sound, no claim about anyone's work.
- The icon above a character comes from what the page itself has it doing (a break, an
  event), never from the wording of a status.
- In the activity log, two live agents of the same type are told apart by the last three
  characters of their id.
- The title bar names the scene's lighting ("Day", "Night") instead of greeting.
- Roles for the Claude Code agent types were added; an unknown role gets a sprite and a
  colour derived from its name.
- The boss is called `You` and uses a generic sprite. Boss settings are plain defaults.
- The chat panel is a read-only activity log; its input is switched off.
- The agent list has a single source of truth (see the comment at the top of `App` in
  `src/App.tsx`), so an event can no longer be overwritten by an animation frame.
- Build: `dist/` holds the built page; images stay in `public/` and are not copied.
