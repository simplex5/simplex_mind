# simplex_mind Design System

**simplex_mind** is a memory and development-management dashboard for AI coding agents. It connects to Claude Code first (other AI platforms later) so a developer can talk to agents, debug their sessions, and manage projects and the persistent memory those agents use — faster than juggling terminals.

The visual language (v2) is a **C64 terminal** look: a charcoal bezel around a dark screen, phosphor-green VT323 headlines, purple outlines, IBM Plex Mono body text, and tiny CSS-box hardware pictograms. Flat, square, no shadows. v1 (Simplex drafting sheet) is archived in `legacy/drafting-v1/`.

## Sources
- `simplex-style/` — local codebase attached by the user (read-only). A complete style kit: `styles.css`, `tokens/`, `components/{core,data,feedback,forms,iso,navigation}`, `guidelines/` specimen cards, `readme.md`. All tokens, components and cards here were imported from it verbatim; changes are noted below.
- `uploads/style-kit/` — C64 Style Kit (deck component sheet + `STYLE.md`) from the user's presentation. Source of the v2 palette, type and pictogram style, used as reference rather than copied verbatim.
- No Figma, no product screens and no logo were provided.

## Products
- **simplex_mind Dashboard** (web app) — the only surface. `ui_kits/dashboard/` is a **proposed** layout built from the Simplex primitives; no existing product UI was supplied to recreate.

---

## CONTENT FUNDAMENTALS
Copy is written like drawing annotations and terminal output: short, literal, technical.

- **Labels**: mono, UPPERCASE, tracked +0.08em. Nouns, not sentences: `ACTIVE SESSIONS`, `CONTEXT WINDOW`, `MEMORY IN CONTEXT`.
- **Buttons**: verb + object, sentence case in source (rendered uppercase by the component): `New session`, `Save to memory`, `Inject into session`, `Stop`. Source examples: `Add node`, `Export DWG`, `Purge rack`, `Discard`.
- **Status words**: one word. `Nominal`, `Caution`/`Attention`, `Fault`, `Running`, `Done`, `Error`.
- **Identifiers are first-class**: show IDs and references the way a drawing shows a DWG number — `S-0142`, `M-128`, `REV C · 2026-07-21`, `DWG SPX-RK-042`. Middle dot ` · ` separates fields.
- **Numbers carry units**, unit in smaller faint type: `48.2 k`, `10.2 kW / 12.0 kW`. Deltas use `▲ ▼`: `▲ 6 today`.
- **Voice**: neutral, impersonal system voice. No "we"; "you" only in prompts/placeholders (`What should the agent remember?`). No exclamation marks, no marketing adjectives.
- **Agent messages** are reported plainly: what was found, what was changed. `isExpired() compares exp (seconds) against Date.now() (milliseconds).`
- **Product name** is always lowercase with underscore: `simplex_mind`.
- **No emoji.**

## VISUAL FOUNDATIONS

**v2 (current): C64 terminal.** Replaced the v1 drafting-sheet look (kept in `legacy/drafting-v1/`). Reference: `uploads/style-kit/` (C64 Style Kit deck + STYLE.md, from a presentation).

- **Frame:** every app view is a bezel (`--bezel` #2b2e34, 12px) around a screen (`--screen` #17191e). Wells for terminal output and packets are `--void` #101114.
- **Color:** phosphor green `#94E089` for headlines, the primary action, active and chosen states. Purple `#6C5EB5` for all outlines and rules. Lavender `#A9A3E3` for labels, icons and arrows. Blue `#7EB8E8` only to tell a second category apart. Text is four greys: bright #edf0f2, body #b8bfc7, muted #9aa3ad, faint #7d8590. Warn #E3D27F and danger #E7837A extend the palette for status.
- **Type:** VT323 for headlines, numbers, card titles and chrome, always uppercase. IBM Plex Mono for everything else. Small labels are uppercase Plex 10.5px, tracked 0.08em, lavender.
- **Borders and cards:** square corners, no fill, `2px solid` purple. The chosen item gets `3px solid` phosphor, at most one per group. Group frames are `2px solid` lavender. Future or drop zones are `2px dashed` purple.
- **Shadows, gradients, blur:** none. Texture is limited to a faint purple 24px grid or 20px dots on workspace backgrounds.
- **Chips:** inline code and tags are filled purple with bright text. Inverse tags: phosphor fill with screen-colored text.
- **Hover and press:** hover fills with purple (`--surface-hover` on rows, solid purple on secondary buttons) or brightens to #edf0f2. Press nudges 1px. Motion is short (90–160ms) with no easing flourishes. The only loop is the blinking block cursor.
- **Chrome voice:** the top bar reads `READY. LOAD "PATH",8,1` with a block cursor. BASIC jokes stay in chrome; content is plain.
- **Layout:** fixed left SideNav (232px), 52px top bar, panels split with 1–2px purple rules. Content reflows; side panels drop below at narrow widths.

## ICONOGRAPHY

- **Pictograms** (`Pictogram` component): tiny CSS-box hardware glyphs (laptop, desktop, GPU, rack, lock, coin) with 2px strokes. Lavender by default, phosphor when highlighted, dashed purple for future items. Used for machines, agents and environments. Never SVG illustrations.
- **UI icons:** Lucide via CDN (`lucide@0.460.0`), 2px stroke, square caps, miter joins, 16–18px, lavender by default and phosphor when active. Lucide is a substitute; the style kit defines no UI icon set.
- **Glyphs:** `>>` and `→` for flow, `·` as the separator, `▲▼` for deltas. No emoji.

## Components
Imported from source (`simplex-style/components`):
- **core/** — Button, IconButton, Badge, Tag, Card
- **data/** — StatReadout, SpecTable, Meter
- **feedback/** — Dialog, Toast, Tooltip
- **forms/** — Input, Select, Checkbox, Radio, Switch
- **navigation/** — Tabs
- **iso/** — IsoRack, IsoUnit, DimLabel (isometric illustration)

### Intentional additions
- **app/SideNav** — the dashboard needs a persistent app rail; the source has only Tabs.
- **app/LogStream** — agent transcripts, tool calls and raw output are the core content of a Claude Code dashboard; no log primitive existed.

## Index
- `styles.css` — entry point (imports only) → `tokens/{fonts,colors,typography,spacing,effects}.css`
- `assets/fonts/` — self-hosted Space Grotesk (variable) and IBM Plex Mono woff2 (Google Fonts substitutes)
- `components/` — React primitives (`.jsx` + `.d.ts` + `.prompt.md` + one `.card.html` per folder)
- `guidelines/` — foundation specimen cards (colours, type, lines, spacing, effects, brand, icons)
- `ui_kits/dashboard/` — simplex_mind dashboard: Overview, Sessions, Memory (`index.html`)
- `thumbnail.html` — project tile
- `SKILL.md` — Agent Skill entry for Claude Code

## Fonts

VT323 and IBM Plex Mono (Google Fonts, self-hosted in `assets/fonts/`), as specified by the style kit.
