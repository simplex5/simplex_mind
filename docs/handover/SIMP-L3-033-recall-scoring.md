# Hand-over: memory tree recall scoring (from machine L3, 2026-10-15)

This file carries work from machine L3 to another machine. Tickets, memory.db, the memory tree and
conversation history stay on each machine and are never pushed (the user's decision). So everything the
next machine needs to continue is written here. It quotes no memory contents. Delete this file when
the work it describes is finished.

## Where the build stands

The memory tree build (L3 epic SIMP-L3-028) has 7 pieces:

| Piece | L3 ticket | State |
|---|---|---|
| 1 measure: recall_log, recall_misses, `simplex memory miss`, `explain --eval` | SIMP-L3-030 | done, in git |
| 2 tree store: nodes, keywords, links, `simplex memory tree …`, `memory_write --path` | SIMP-L3-031 | done, in git |
| 3 backfill: `simplex memory tree draft` / `apply` | SIMP-L3-032 | done, in git |
| 4 activation recall (4a walk + tiers; 4b linked projects, archive, `--include-retired`) | SIMP-L3-033 | **4a in git as unreviewed WIP; on hold** |
| 5 reply check Stop hook | SIMP-L3-034 | not started |
| 6 refile loop and review queue | SIMP-L3-035 | not started |
| 7 reset shown-once list on compaction | SIMP-L3-036 | not started |

Related L3 tickets:
- SIMP-L3-044: a machine whose tree is not built says so at session start.
- SIMP-L3-045: the `[Image: source: …]` line is read as a user turn.
- SIMP-L3-046: the recall scoring battery, the next job.

**The 4a WIP commit is live code.** Hooks run from the checkout, so after a pull this machine's
recall is the 4a walk at the "quiet" setting (TEXT_BASE 0.7, SHOW_FLOOR 0.9). Until this machine's
tree is built, every memory counts as unfiled and is matched by the old word-and-meaning match over
the whole pool, so recall behaves close to before. 4a has passed pytest on macOS (1060 passed). It
has not been reviewed and has never run on Windows.

## What happened (four uncontrolled tuning rounds)

| Round | Change | One logged miss (L3 case) | New / lost admits, 25 messages | Short messages admitting |
|---|---|---|---|---|
| 1 4a build | situation (message + 3 turns + tickets) walks the tree; category match = sum of words | found, margin +0.005, carried by importance | 14 / 10 (recount) | — |
| 2 rework 1 | turn word cap 8, capped category match, memory's own words lead (text-led), whole-pool unsorted match, once-per-session counting | missed, −0.277 | 10 / 11 | none |
| 3 rework 2 | category leads (the user's decision), at most 2 per category | missed on live tree; −0.092 when also filed under the lit category | 4 / 13 | none at floor 0.9 |
| 4 rework 3 | each word lights a category at most halfway (TERM_MAX 0.5) | same as round 3; found (+0.102) only at a floor where every short message admits | 4 / 13 (quiet) or 22 / 11 (finds it) | none / all |

The user's verdict: the rounds are not a basis for choosing. Formula, constants, sample, counting rule,
baseline and acceptance all moved between rounds, and only one case was labelled. The full
rounds report with every table is on L3 at `.work/SIMP-L3-033/recall-scoring-rounds.md`; the sections
above are its summary.

Hypotheses for the battery to test:
1. A long previous reply swamps the message when every word counts.
2. One name word can saturate a category.
3. The conversation's topic lights its category on every message, so one signal decides both "what
   are we talking about" and "what does this message need". This one is architectural.
4. Words common across a project carry no text signal.
5. Where a memory is filed matters as much as the formula.

## Rulings and decisions that bind the next work

Re-record each in this machine's memory.db (`--type decision`, with its cost if wrong), then
continue.

- **Design (the user):**
  - Recall is pure logic on abstraction keywords; there are no yes/no gates.
  - A memory's score comes mainly from the strength of the tree path that reaches it, with its own
    words only adjusting it (rework 2 onward).
  - Projects are isolated; linked projects take part at reduced weight.
  - Databases are never pushed.
- **Tiers (the user):**
  - Sorted categories come first.
  - Each scope's `unsorted` node is not lit by keywords. Its memories, and unfiled ones, are matched
    by the old word-and-meaning match, and only when the best sorted score is below UNSORTED_GATE.
  - The archive (retired memories with no successor) is reached only below ARCHIVE_GATE, which is
    lower than UNSORTED_GATE. At most one archived memory is shown, labelled.
- **Shown memories:** each names its tree path and its ticket ids. Subagents get no recall of their own.
- **Orchestrator rulings in force:**
  - Piece 4 is split into 4a and 4b, with one checklist after 4b.
  - A child category's share of its parent's strength is capped by OWN_FULL.
  - The replay rebuilds a message's situation from its transcript, then conversation history, then
    stored terms, then the message alone.
  - The marker line format is unchanged.
  - Turn/ticket word cap of 8; capped category match; per-word cap TERM_MAX; unsorted tier scored over
    the whole pool; new admits counted once per session; at most 2 shown per category.
- **the user's working rule (2026-10-15):**
  - Tuning decisions come from controlled experiments: the same labelled scenarios (about 20) under
    every variant, one factor changed at a time.
  - Never from one example.
  - Data reports are plain markdown with tables; the user renders them with Claude Design.

## Next: the recall scoring battery (L3 SIMP-L3-046)

1. **Build this machine's tree first.** Run `simplex memory tree draft`. Name and describe every node
   in the draft file, the user reviews it, then run `simplex memory tree apply <file> --dry-run`, then
   `apply`. The procedure is in CLAUDE.md, "Memory tree". The draft refuses on a tree that already has
   nodes.
2. **Make every scoring choice a setting.** Add a `RecallConfig` dataclass in `memory/memory_tree.py`,
   taken by `walk()` and `memory_recall.decide()`, defaulting to the live values. Its fields:
   - own match: sum | capped, plus TERM_MAX
   - turn word cap
   - text mode: message only | whole situation
   - TEXT_BASE, IMP_STEP
   - per-category cap
   - unsorted tier: sub-pool | whole pool
   - SHOW_FLOOR, UNSORTED_GATE
3. **The battery file** (under `database/memory/`, gitignored machine data): about 20 real messages
   from this machine's conversation history. Each case pins its message, its last three turns as text,
   its tickets, scope and time, plus the user's labels: `must_show` and `ok_to_show` memory ids. The mix:

   | Kind | Count |
   |---|---|
   | real misses (the user had to repeat a fact) | 5 |
   | messages where a known memory should show | 5 |
   | short task messages (nothing should show) | 5 |
   | on-topic messages that need nothing | 5 |

   The agent drafts the cases; the user approves every label in a table before any run.
4. **The runner:** `simplex memory battery --file <battery> --db <snapshot copy> --variants … --sweep
   floor`. Read-only, no model calls. The tree (as built vs refiled) is varied as its own factor.
5. **Variants:**

   | Variant | What it is |
   |---|---|
   | V0 | old recall |
   | V1 | round 1 |
   | V2 | round 2 |
   | V3 | round 3 |
   | V4 | round 4 |
   | V5 | turns pick the category, but showing needs the message's words or meaning (hypothesis 3) |

6. **The results report:**
   - per case × variant: hit or miss, plus wrong memories
   - per variant: share of must-show memories shown, wrong memories per message, quiet cases kept
     quiet, and a floor sweep

   the user picks the variant and floor. Then 4a is reviewed, the chosen config committed as the
   default, and 4b follows.

## Tickets to recreate on this machine

Create these in this machine's own SIMP namespace and note the L3 id on each:
- the epic (L3-028)
- piece 4 (L3-033), with findings F1–F7 summarised above
- pieces 5–7 (L3-034..036)
- the rollout (L3-044)
- the image-line bug (L3-045)
- the battery (L3-046)

When both machines have worked on it, the L3 tickets are closed with a note pointing here.
