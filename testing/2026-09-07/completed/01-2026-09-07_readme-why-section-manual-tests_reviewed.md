# README why-section — manual tests (SIMP-D2-116)

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `01-2026-09-07_readme-why-section-manual-tests_reviewed.md`. Ticket SIMP-D2-116 closes only on your marks.

**Verified against:** 65aa7069091042fd6b214b9fb29b711f2d5c9061 — re-stamped 2026-09-27 (SIMP-D2-134) from c6875c4 after re-running A1-A3 as pasted; the only README edit since (fd81f54, SIMP-D2-130) is in the Features and Installation sections, outside this one.
**Covers:** README.md
**Branch under test:** develop — this check is only valid on a checkout that carries the
code (a different branch runs different code; verify after the merge, not before).

What changed: README.md gained one level-2 section, "Why does an AI need a brain? (the
five-year-old version)", between the three `>` callouts and `## Architecture`. It is the
helper-and-backpack analogy with four bullets that map back to memory, tickets, conversation
history, and hooks and gates. Nothing else in the file moved. No italics, by your request.

Every step is read-only. Steps A1–A3 are greps; A4 is your own read-through and is the one
that matters.

## Prerequisites

- [x ] Git Bash in `H:/projects/simplex_mind` with the venv active (prompt starts with `(venv)`):
      ```
      cd /h/projects/simplex_mind
      source venv/Scripts/activate
      ```
      PowerShell: `venv\Scripts\Activate.ps1`. Inside a Claude session the venv is not
      active: use `! venv/Scripts/simplex.exe ...` instead of `! simplex ...`.
- [x ] `git branch --show-current` prints `develop`.
- [ x] `git pull` prints `Already up to date.` or fast-forwards to `65aa706` or later.

---

## A. The section is where the plan put it, and says what the plan said

- [x ] **A1. The heading exists exactly once and is the first section, directly before Architecture.**
      ```
      grep -n -E '^## ' README.md | head -2; grep -c '^## Why does an AI need a brain? (the five-year-old version)$' README.md
      ```
      Pass: `13:## Why does an AI need a brain? (the five-year-old version)`, then `40:## Architecture`, then `1`. <!-- src: README.md lines 13 and 40 at 65aa706 -->
      Fail: the first `## ` line is `Architecture` (section missing), a count other than `1`, or the heading at a different line (something else moved).

- [ x] **A2. The four bullets end with the four mappings, in this order.**
      ```
      sed -n '/^## Why does an AI/,/^## Architecture/p' README.md | grep -o -E '\((memory|tickets|conversation history|hooks and gates)\)$'
      ```
      Pass: four lines — `(memory)`, `(tickets)`, `(conversation history)`, `(hooks and gates)`. <!-- src: README.md the four "- **A ...**" bullets in the new section -->
      Fail: fewer than four lines, or a different order.

- [ x] **A3. The section is 28 lines long and contains no italics.**
      ```
      s=$(sed -n '/^## Why does an AI/,/^## Architecture/p' README.md); echo "lines=$(echo "$s" | wc -l) italics=$(echo "$s" | grep -c -E '(^|[^*])\*[^*]+\*([^*]|$)')"
      ```
      Pass: `lines=28 italics=0`. <!-- src: README.md lines 13–40 inclusive; bold uses double asterisks, which the pattern skips -->
      Fail: `lines=1` (the section is missing — the range collapses to nothing) or `italics=` anything but `0`.

- [x ] **A4. Read it as a newcomer would. This box is your judgement, not a grep.**
      Open `README.md` (an editor preview, or `sed -n 13,40p README.md` in the terminal) and read
      the section top to bottom once, without reading anything else on the page.
      Pass: you can say in one sentence, using only what the section told you, why someone
      would pair simplex_mind with an AI. Write that sentence here: ____
      Fail: a sentence you would have to look up (paste it), a word a five-year-old would not
      know that the text does not explain (paste it), or the analogy breaks somewhere (say where).

---

## Known limits

- README.md only. HUMAN_INSTRUCTIONS.md, SETUP.md and AGENTS.md keep their technical openings;
  say if you want the same plain-language paragraph mirrored there.
- Rendering on GitHub is not checked here — develop has not been pushed since this commit. The
  section uses only headings, bold and bullets, which render the same as the rest of the file.

## Dev command appendix

| Command | What it does |
|---|---|
| `source venv/Scripts/activate` | Puts `simplex` on PATH for this terminal window (not needed for these greps) |
| `grep -n -E '^## ' README.md` | Lists the level-2 headings with line numbers; read-only |
| `sed -n '/^## Why does an AI/,/^## Architecture/p' README.md` | Prints the new section (inclusive of the next heading line); read-only |
| `sed -n 13,40p README.md` | The same section by line number, for the read-through |

Nothing here writes anything.
