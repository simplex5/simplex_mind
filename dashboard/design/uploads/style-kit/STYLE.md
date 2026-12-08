# C64 Terminal Deck — Style Spec

Retro Commodore-64 boot-screen aesthetic for 1920×1080 decks. Dark charcoal bezel, phosphor-green VT323 headlines, purple outlines, IBM Plex Mono body. Flat, no gradients, no shadows, no rounded cards. Hardware is drawn as tiny CSS-box pictograms, never SVG illustrations or emoji.

Reference file: `C64 Style Kit.dc.html` (content-free slide templates + component sheet). Uses `deck-stage.js`.

## Fonts
Google Fonts: `IBM Plex Mono` 400/500/600 + `VT323`.
- **VT323** — headlines, numbers, labels-as-callouts, terminal lines. Always UPPERCASE.
- **IBM Plex Mono** — body, captions, table text, meta. Sentence case for body; UPPERCASE for small meta labels.

## Palette
| Role | Hex |
|---|---|
| Page/body bg | `#101114` |
| Bezel (slide bg) | `#2b2e34` |
| Screen (inner panel) | `#17191e` |
| Phosphor green — headlines, primary accent, "chosen" | `#94E089` |
| Purple — outlines, rules, dashed lines | `#6C5EB5` |
| Lavender — glyph strokes, sub-labels, arrows | `#A9A3E3` |
| Secondary accent (blue, use only for a 2nd category) | `#7EB8E8` |
| Text bright (emphasis, names) | `#edf0f2` |
| Text body | `#b8bfc7` |
| Text muted (default/meta) | `#9aa3ad` |
| Purple fills (bar tiers, dark→bright) | `#2a2444` · `#494073` · `#5a4f96` · `#6C5EB5` |
| Text on purple fills | `#d6d1ee` · `#e3dff5` · `#edf0f2` |

Inverse tag: green bg `#94E089` + `#17191e` text, or purple bg `#6C5EB5` + `#edf0f2` text.

## Slide frame (every slide)
- `<section>`: bg `#2b2e34`, padding `44px 48px` (the bezel).
- Inner screen: 100%×100%, bg `#17191e`, padding `30px 60px 28px` (title/closing: `40px 80px`), flex column, gap 14–22px, default color `#9aa3ad`, font IBM Plex Mono.
- **Header bar** (VT323 28px, green, line-height 1.3):
  - line 1 centered: `**** [DECK NAME] — [SECTION] **** · [STATUS LINE]`
  - line 2 left: `READY. LOAD "[SLIDE]",8,1` + block cursor (inline-block 15×24px green).
- **Headline block**: VT323 60px green, lh 1.0, UPPERCASE, ends with a period. Subhead Plex 20px `#b8bfc7` lh 1.4.
- **Footer kicker** (optional): VT323 26px green, centered, one line.

## Type scale (at 1920×1080)
- Hero: VT323 96–130px green (title/closing only)
- Headline: VT323 56–60px green
- Big number: VT323 38–104px green or `#edf0f2`
- Card title: VT323 26–36px
- Row label: VT323 27px green, fixed 165px column
- Body: Plex 19–21px `#b8bfc7`, lh 1.35–1.45
- Meta/caption: Plex 15–18px `#9aa3ad`, often UPPERCASE with ` · ` separators
- Never below 14px.

## Components
- **Card**: `border: 2px solid #6C5EB5`, padding `14–24px 18–28px`, square corners, no fill. **Highlighted/recommended card**: `border: 3px solid #94E089`, title in green.
- **Outer group frame**: `2px solid #A9A3E3`.
- **Key/value rows**: VT323 green label (165px) + Plex body, `align-items: baseline`, gap 16px.
- **Stat card**: big VT323 number (38px) + 16px Plex caption.
- **Field list**: lavender UPPERCASE label, `<br>`, `#edf0f2` value.
- **Inline code chip**: bg `#6C5EB5`, color `#edf0f2`, padding `1px 8px`.
- **Flow arrows**: 2px line + VT323 `>>` in the accent color; or `→` in lavender 26px.
- **Dashed rules**: `2px dashed #6C5EB5` for thresholds/reference lines; green dashed for the key threshold.
- **Future / projected items**: dashed `#6C5EB5` outline, lavender text.
- **Error/callout box**: card with VT323 green title like `?SYNTAX ERROR — …`.
- **Legend swatch**: 12×12 inline-block.

## Pictograms (CSS boxes, 2px strokes, lavender default / green when highlighted)
- **Laptop**: screen box 24×15 `border 2px, radius 2px` + base bar 32×3 filled, 1px gap. Scale ×2 for hero (50×30 / 64×5, 3px stroke).
- **Desktop/server box**: 30×23 rectangle, radius 3.
- **GPU box**: 44×28 rectangle with three 4×14 vertical filled bars inside.
- **Rack server**: 34×30 box with three 3px horizontal bars.
- **Lock**: shackle 16×9 (border, no bottom, radius 8px 8px 0 0) over body 26×15.
- **Coin**: 30px circle with VT323 `$`.
- **Future device**: same shape, dashed `#6C5EB5`.

## Voice
- Headlines: short declaratives, UPPERCASE, end in a period. C64/BASIC jokes allowed in chrome only (`READY.`, `LOAD "X",8,1`, `RUN`, `?SYNTAX ERROR`).
- Body: plain, factual, sentence case.
- Separators: ` · ` (middle dot).

## Rules
- Inline styles only; repeat literals per slide.
- Max one highlighted (green-border) element per group.
- Blue `#7EB8E8` only when two categories must be told apart (green = A, blue = B).
- No gradients, shadows, emoji, rounded containers, or SVG illustration (SVG only for simple geometric lines/rings).
