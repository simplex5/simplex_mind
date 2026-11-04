# Hand-over: sized delegated work on the other machines (SIMP-D1-200, 2026-11-04)

## What changed on develop
- Every delegated ticket gets a size first: `ticket_update.py --id <ID> --size S|M|L --note "Size M: <reason>"`.
- **S:** `implementer-s` builds it, with no review agent.
- **M:** `implementer-m` builds it in one go, and `code-reviewer-m` reviews it once.
- **L:** at most 3 pieces, built by `implementer-l` in strict order, then a final review by `code-reviewer-l`.
- Fix rounds stop after 2, and each re-check goes to `rechecker`.
- The procedure is in `.claude/skills/delegated-work/SKILL.md`.
- The old `implementer`, `project-implementer` and `code-reviewer` agents are gone. A launch by those names is refused.
- Models: implementers are haiku/high for S, opus/medium for M and opus/high for L. code-reviewer-m is opus/medium and code-reviewer-l is opus/high. rechecker, verifier, researcher and scribe are haiku/high.

## On each machine, in order
1. Pull develop in simplex_mind:
   ```
   git -C ~/projects/simplex_mind pull
   ```
   On Windows, the path is the brain's folder.
2. Migrate the ticket databases to v6 by running any ticket command once per project. For example:
   ```
   venv/bin/simplex ticket list --limit 1
   ```
   Then confirm with `venv/bin/simplex doctor`. It reports "v6 schema" when the migration is done.
3. Projects with their own roles in a `simplex.yaml`:
   - Give each implementer role a `sizes:` block under `claude_code:`, replacing its `model:` and `effort:`. The format is in docs/project-layer-spec.md section 3.4:
     ```yaml
     claude_code:
       tools: [...]
       sizes:
         s: {model: haiku, effort: high}
         m: {model: opus, effort: medium}
         l: {model: opus, effort: high}
     ```
   - Set the project's device or playtest verifier to opus/medium.
   - Leave design and security roles at opus/high.
   - Commit the role files in the project's own repo.
   - Then regenerate:
     ```
     venv/bin/simplex project use <project>
     ```
4. Edit every project ref file that still names `code-reviewer`, `project-implementer` or an unsized implementer role. Use `<role>-<size>` for those roles, and `code-reviewer-m`/`-l` for reviews.

## Done on D1 already
- D1's project with its own roles had its role files sized, and the ref files of the projects registered on D1 were updated.
- The Unity project lives on the Windows machine, so its roles still need step 3 there.
