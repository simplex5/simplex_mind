# Memory-recall precision on short and generic prompts — manual tests (SIMP-D2-092)

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `06-2026-09-06_recall-precision-manual-tests_reviewed.md`. Ticket SIMP-D2-092 closes only on your marks.

**Verified against:** c331ff2535412fe66ad3dd7c8a2219d1f83220f2 (the working tree also carried
untracked reviewer notes — `random_docs/`, `.hermes_scratch_*.py` — which are not under test)
**Covers:** src/utils/agent_skills/memory/memory_recall.py, src/simplex_cli/cli.py
**Branch under test:** develop — this check is only valid on a checkout that carries the
code (a different branch runs different code; verify after the merge, not before).

This round proves that the memory-recall hook no longer injects noise on short or generic
prompts (the four misses of 2026-09-06 plus "lets work on ticket 092"), that genuinely
related prompts still fire, and that every decision is now readable from hooks.db and from
the new `simplex memory explain` command. Every step in A and B is read-only: `explain`
writes no hook row, no access bookkeeping, no session state.

## Prerequisites

- [ ] Git Bash in `H:/projects/simplex_mind` with the venv active (prompt starts with `(venv)`):
      ```
      cd /h/projects/simplex_mind
      source venv/Scripts/activate
      ```
      PowerShell: `venv\Scripts\Activate.ps1`. Inside a Claude session the venv is not
      active: use `! venv/Scripts/simplex.exe ...` instead of `! simplex ...`.
- [ ] `git branch --show-current` prints `develop`.
- [ ] `git pull` prints `Already up to date.` or fast-forwards to `c331ff2` or later.

Reading an `explain` block: `signal tokens:` are the prompt words that may count; `dropped`
are the ones that may not (brain vocabulary, pool-common words, digits, short tokens);
`emb=` says whether the prompt embedding ran; each verdict line is
`#<id> <path> b=<bm25> cov=<coverage> c=<cosine>` where path is `kw` (keyword),
`combined`, `emb` (semantic rescue) or `none`. <!-- src: memory_recall.py explain, _verdict -->

The memory pool grows as memories are written, so `pool: N candidates` may be higher than
quoted here and a REJECTED line may name a different id — expected, do not report. Only
the ADMITTED block is asserted.

---

## A. The five miss prompts inject nothing (or only a defensible hit)

- [ ] **A1. Zero shared words, cosine below the floor — nothing.**
      ```
      simplex memory explain "is there a way to trigger garbage collection?"
      ```
      Pass: `signal tokens: way, trigger, garbage, collection`, `emb=ran`, then
      ```
      ADMITTED:
        (none)
      ```
      and the first REJECTED line reads `#35 none b=0.00 cov=0.00 c=0.63  shared: -`
      (yesterday this prompt injected #35 and #38 on the strength of that 0.63).
      <!-- src: memory_recall.py explain; MIN_COSINE = 0.70 -->
      Fail: any line under ADMITTED. Paste the block.

- [ ] **A2. The GitHub question — none, or only the GitHub-backup entry.**
      ```
      simplex memory explain "how often does garbage collection run on github servers? i see a memory-recall marker saying #35, #38"
      ```
      Pass: `dropped (noise/digits/short): 35, 38, memory` and ADMITTED contains at most
      `#14 emb b=0.00 cov=0.10 c=0.72  shared: github` and
      `#315 emb b=0.00 cov=0.10 c=0.71  shared: github`.
      Expected — do not report: #14 (the Animal Town GitHub backup) at 0.72 is the one
      borderline accepted by design (a GitHub question recalling the GitHub entry, one
      shared signal word); #315 is the memory recording this very retune — it quotes the
      GitHub example, which makes it a semantic neighbour of the prompt. Raising the floor
      to shut both out would also shut out real paraphrases (measured at 0.72–0.83).
      <!-- src: memory_recall.py MIN_COSINE comment -->
      Fail: any other id under ADMITTED, or #35/#38/#87 anywhere in ADMITTED. Paste the block.

- [ ] **A3. Generic "memory/tokens" prompt — only the entry that is actually about it.**
      ```
      simplex memory explain "how many tokens were used due to those memory recalls that were poor matches?"
      ```
      Pass: `dropped (noise/digits/short): memory`, and ADMITTED is either `(none)` or
      exactly `#315 emb b=0.00 cov=0.29 c=0.71  shared: recalls, tokens` (the retune
      memory — a genuine hit for this question).
      Fail: #180 or #311 or #191 under ADMITTED (yesterday's hits: a merge-gate log and
      the Hermes memory-split decision, admitted on `matches`/`tokens`/`memory` alone).

- [ ] **A4. Brain vocabulary carries nothing — nothing.**
      ```
      simplex memory explain "make this a ticket with all the evidence from this conversation. i need to clear the context before we work on it"
      ```
      Pass:
      ```
      signal tokens: conversation, clear
      dropped (noise/digits/short): context, evidence, ticket, work
      emb=skipped(signal=2)
      ```
      and `ADMITTED:` / `(none)`. Two signal words need both to match; no entry has both.
      <!-- src: memory_recall.py BRAIN_NOISE, MIN_EMBED_TOKENS -->
      Fail: #196 or #83 (yesterday's hits) or anything else under ADMITTED.

- [ ] **A5. This session's own opener — nothing, and the embedding never ran.**
      ```
      simplex memory explain "lets work on ticket 092"
      ```
      Pass: `signal tokens: (none)`, `dropped (noise/digits/short): 092, ticket, work`,
      `emb=skipped(signal=0)`, ADMITTED `(none)`. (At 03:21 today this prompt injected
      #38 and #37 on `work` + `ticket`.)
      Fail: any ADMITTED line, or `emb=ran`.

---

## B. Related prompts still fire, by the right path

- [ ] **B1. Short related prompt wins by keywords, no embedding needed.**
      ```
      simplex memory explain "what did we decide about the closure guard"
      ```
      Pass: `emb=skipped(strong-keywords)` and ADMITTED is exactly
      ```
      #302 kw b=1.00 cov=0.67 c=0.00  shared: closure, guard
      #217 kw b=0.71 cov=0.67 c=0.00  shared: closure, guard
      ```
      <!-- src: memory_recall.py analyse (strong keyword path) -->
      Fail: ADMITTED `(none)`, or an id that is not about the closure guard. Paste the block.

- [ ] **B2. Paraphrase with no shared words is rescued by the embedding.**
      ```
      simplex memory explain "do old transcripts get deleted automatically after some time"
      ```
      Pass: `emb=ran` and ADMITTED contains `#87 emb b=0.00 cov=0.00 c=0.72  shared: -`
      (#87 = the 2026-07-27 decision that transcript retention stays manual-only).
      Expected — do not report: `#181 kw b=1.00 cov=0.40 c=0.60  shared: deleted, old`
      may appear above it (a keyword hit on `deleted` + `old`).
      Fail: #87 absent from ADMITTED. Paste the block.

- [ ] **B3. `explain` with no prompt says how to use it.**
      ```
      simplex memory explain
      ```
      Pass: `usage: memory_recall.py --explain "<prompt>"` on stderr, nothing else.
      <!-- src: memory_recall.py main -->

---

## C. The live hook (mechanism smoke — ids may differ, the format may not)

- [ ] **C1. A related prompt fires a marker in a real session.** Start a fresh Claude
      session in `H:/projects/simplex_mind` on develop and type, as your first prompt:
      ```
      what did we decide about the closure guard for user reported bugs
      ```
      Pass: a `[memory-recall: #…]` line appears in the terminal (today's pool answers
      `[memory-recall: #217, #302]`; a different id is not a failure — paste it). Type the
      prompt exactly — extra words change the scores quoted in C2.
      Fail: no `[memory-recall: …]` line at all. Note whether a `[memory-recall degraded: …]`
      line appeared instead and paste it.

- [ ] **C2. The hook row says which path admitted what, at which scores.** In the venv shell:
      ```
      venv/Scripts/python.exe -c "import sqlite3; con=sqlite3.connect('database/hooks.db'); print(con.execute(\"select outcome, reason from hook_events where hook='memory_recall' order by id desc limit 1\").fetchone())"
      ```
      Pass: `('fired', '#217 kw b=1.00 cov=0.80 c=0.82; #302 combined b=0.54 cov=0.40 c=0.72')`
      — the ids may differ (see C1); the shape `#<id> <path> b=… cov=… c=…` may not.
      <!-- src: memory_recall.py _reason -->
      Fail: a bare `#217,#302` (old format) or a `no-match` row for that prompt. Paste it.

- [ ] **C3. A miss row names the best rejected candidate.** In the same session type:
      ```
      is there a way to trigger garbage collection?
      ```
      then rerun the C2 command.
      Pass: no `[memory-recall: …]` marker for that prompt, and the row reads
      `('skipped', 'no-match best=#35 none b=0.00 cov=0.00 c=0.63 signal=4 emb=ran')`
      (the best-rejected id may differ; `no-match best=#… signal=4 emb=ran` may not).
      Fail: a `fired` row for that prompt. Paste it.

---

## Known limits

- The cosine floor (0.70) and the static noise list were calibrated on the pool the hook
  sees **on develop**: scope `global`, importance ≥ 6, 129 entries at the time (memory.db
  held 314; 305 pass the importance gate, so the real slice is scope, not importance). On a
  project branch the pool adds that project's entries (animal-town: +154) and the vocabulary
  shifts; the pool-frequency cut recomputes per call, the static list and the 0.70 floor do
  not. Embeddings are bge-small.
- Prompts with fewer than four signal tokens are keyword-only (the embedding is skipped and
  logged as `emb=skipped(signal=N)`); a paraphrase that short cannot be rescued.
- A memory that quotes a noise prompt becomes its semantic neighbour (A2/A3, #315). That is
  the rescue path working as designed, not a floor defect.
- Project-specific vocabulary is removed only where the 20% pool-frequency cut catches it.
- Nothing here measures token spend; the ticket's ~1,100-token estimate was chars/4.

## Dev command appendix

| Command | What it does |
|---|---|
| `source venv/Scripts/activate` | Puts `simplex` on PATH for this terminal window |
| `simplex memory explain "<prompt>"` | Replays the hook's decision for a prompt against the current pool; read-only (no hooks.db row, no access bookkeeping, no session state). Loads the local embedding model (~1 s) when the prompt has ≥ 4 signal tokens and keywords alone do not settle it |
| `venv/Scripts/python.exe -c "import sqlite3; …"` | Reads the newest memory_recall row from `database/hooks.db` |
| `venv/Scripts/python.exe -m pytest tests/test_memory_recall.py -q` | The 21 unit tests behind this round (all green at c331ff2) |

No step spends model tokens beyond the two live prompts in C, which are ordinary session
prompts. Nothing here writes anything except the C prompts' normal hook rows.
