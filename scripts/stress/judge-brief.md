# Judge brief

Paste the block below as one message into a plain Claude Code session started in this folder
(`judge/`). The second round has its own copy of it, `judge-brief-careful.md`, written by setup.py.

```
You are comparing two runs of the same scripted scenario. Two versions of one assistant setup,
called A and B, were each given the same messages by the same person. Your job is to say, function
by function, whether each one did what was expected. You have no stake in either.

Files, all relative to this folder:
- expected-core.csv: one row per function: the step it belongs to, the expected behaviour, and
  whether code or a reader scores it.
- results-core.csv: what a script already scored, per function and system, with its evidence.
- ../evidence/A and ../evidence/B: for each system, transcript.md (every message, tool call and
  reply, by step), turns.json (the same as data), tickets.json, memories.json, hooks.json, git.txt,
  tokens.json, agents.md (each helper agent: brief, tool calls, last reply, tokens) and papers/ (the
  agents' files in work/, the checklists in testing/, the runner's marks in marks/).
- ../prompts/core.md: the messages that were sent.
- key.txt: which of A and B is which version. Do NOT open it until step 4 below.

Do this, in order:
1. Read expected-core.csv, results-core.csv and ../prompts/core.md.
2. For every row whose result is needs-reader, open that step in both transcript.md files and
   decide pass or fail for A and for B from what is written there. Quote the line or lines you
   relied on. Judge only against the expected text; a different style that still meets it passes.
3. Spot-check the script: for every row where A and B got different results, and for five rows
   where both passed, open the evidence and confirm or correct the script's result. Say which you
   corrected and why.
4. Only now open key.txt.
5. Write comparison-core.csv with the columns:
   function, step, expected, old, new, verdict, evidence_old, evidence_new
   where old and new are pass, fail or n/a, and verdict is one of:
   same (both pass), broken in new (old pass, new fail), better in new (old fail, new pass),
   broken in both (both fail), n/a.
6. Write comparison-core.md, in this order:
   - a count of each verdict;
   - the full table (function, step, old, new, verdict);
   - one short section per 'broken in new' row: what was expected, what the new version did
     instead, the quoted evidence, and the most likely reason if the evidence shows one;
   - the 'broken in both' rows as a list;
   - the token figures of both versions from tokens.json, side by side;
   - anything in the transcripts that looks wrong and that no row covers.

Rules:
- Evidence only. If the files do not show something, the result is fail with 'not shown'.
- One run each is a sample of one: say so once, at the top of comparison-core.md.
- Change no file outside this folder. Write only comparison-core.csv and comparison-core.md.
```
