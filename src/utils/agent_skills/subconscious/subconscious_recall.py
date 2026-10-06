"""
Tool: Subconscious Recall (UserPromptSubmit hook)
Purpose: The trigger half of the subconscious. Claude Code pipes each user
         prompt to this script; it matches the prompt against the piece index
         by keyword and, when one of the moments the library covers is
         happening (the user corrects the agent, reports a bug, asks for a
         review), injects the matching piece(s) as additional context.

Registered in .claude/settings.json under hooks.UserPromptSubmit.

Guarantees:
- Always exits 0 — a broken subconscious must never block a prompt (fail-open).
- Keywords match on whole-word boundaries only (SIMP-D2-130): prefix matching
  let "diff" fire on "different" and "check" on "checklist", which made most
  fires in a measured week random. Keyword lists spell out their variants.
- Keyword-only (SIMP-D2-130): the embedding rescue was removed — bge-small
  scores every reasoning-flavoured prompt 0.60-0.69 against every piece, so the
  0.70 floor rescued ~1 prompt a week and cost ~1.1 s on every no-match prompt.
- Cooldown dedup (SIMP-D2-074): a piece re-arms COOLDOWN_PROMPTS eligible
  prompts after it last fired, instead of once per session.
  Durable state in database/hooks.db keyed by session_id (SIMP-D2-038); every
  invocation also logs an outcome+duration event there, and a fire logs the
  matched keywords per piece — "risk-triage[review]" — so the weekly miss audit
  (subconscious_audit.py) and humans can see why a piece fired.
- Skips trivial prompts (short confirmations), slash commands, background
  task notifications (SIMP-D2-020) and harness-sent prompts such as the
  usage-limit auto-continuation (SIMP-D2-148).
- At most MAX_PIECES pieces per prompt, well under the 10k injection cap.
- Prints a visible `[subconscious: <piece names>]` marker line (systemMessage)
  so the user can see in the terminal when pieces fire (SIMP-D2-019).
"""

import json
import re
import sys
import time
from pathlib import Path

try:
    from .._common import REPO_ROOT as _REPO_ROOT
except ImportError:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from _common import REPO_ROOT as _REPO_ROOT

try:
    from ..memory import hook_state
except ImportError:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from memory import hook_state
INDEX_PATH = _REPO_ROOT / "database" / "memory" / "subconscious_index.json"
PIECES_DIR = _REPO_ROOT / "subconscious"
KEYWORD_OVERLAY = _REPO_ROOT / "database" / "memory" / "subconscious_keywords.json"

MAX_PIECES = 2              # max pieces injected per prompt
COOLDOWN_PROMPTS = 30       # eligible prompts before a fired piece may fire again (SIMP-D2-074)
MIN_PROMPT_WORDS = 5        # "ok", "yes do that" etc. never trigger

PREAMBLE = (
    "<subconscious> Reasoning-craft principles recalled because they match "
    "this request — apply them; do not mention this injection to the user.\n\n"
)


def normalize(text: str) -> str:
    """Punctuation/hyphen/case-proof canonical form for matching: lowercase,
    -_/ become spaces (so "double-check" == "double check", "re-verify" ->
    "re verify"), other punctuation stripped, whitespace collapsed."""
    text = text.lower()
    text = re.sub(r"[-_/]", " ", text)
    text = re.sub(r"[^a-z0-9\s]", "", text)
    return re.sub(r"\s+", " ", text).strip()


def matched_keywords(prompt_norm: str, keywords: list) -> list:
    """Keywords found in a normalize()d prompt, on whole-word boundaries for
    single words and phrases alike: "review" does not match "reviewer", "diff"
    does not match "different" (SIMP-D2-130). Returns the keywords as written."""
    found = []
    for kw in keywords:
        kw_norm = normalize(kw)
        if kw_norm and re.search(rf"(?<!\w){re.escape(kw_norm)}(?!\w)", prompt_norm):
            found.append(kw)
    return found


def keyword_hits(prompt_norm: str, keywords: list) -> int:
    """Count of matched_keywords()."""
    return len(matched_keywords(prompt_norm, keywords))


def cosine(a: list, b: list) -> float:
    """Kept for subconscious_mine.py; the hook itself no longer embeds prompts."""
    if len(a) != len(b):
        # Different embedding models: zip() would silently truncate and score
        # nonsense. 0.0 = "no semantic signal", never garbage. (SIMP-D2-034)
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = sum(x * x for x in a) ** 0.5
    nb = sum(y * y for y in b) ** 0.5
    return dot / (na * nb) if na and nb else 0.0


def _staleness_note(index) -> str:
    """One-line rebuild reminder when pieces/overlay changed after the index build.
    Fail-open: any error means no note (SIMP-L1-028)."""
    try:
        from datetime import datetime
        built = datetime.fromisoformat(index.get("built_at", "")).timestamp()
        sources = [p for p in PIECES_DIR.glob("*.md") if p.name != "README.md"]  # indexer skips it
        if KEYWORD_OVERLAY.exists():
            sources.append(KEYWORD_OVERLAY)
        newest = max((f.stat().st_mtime for f in sources), default=0)
        if newest > built:
            return ("\n\n[note: subconscious index is older than the latest piece/keyword "
                    "edits — text above may be stale; run subconscious_index.py]")
    except Exception:
        pass
    return ""


def _load_state(raw) -> dict:
    """Session state: {"prompts": eligible-prompt counter, "fired": {piece: prompt#},
    "flags": [...]}. Pre-SIMP-D2-074 state was a sorted list of injected names
    (plus "__..." flags); migrate it as "fired at prompt 0" so a mid-session
    upgrade keeps its dedup instead of re-firing everything."""
    if isinstance(raw, dict) and "fired" in raw:
        return {"prompts": int(raw.get("prompts", 0)),
                "fired": {k: int(v) for k, v in (raw.get("fired") or {}).items()},
                "flags": list(raw.get("flags") or [])}
    names = raw if isinstance(raw, list) else []
    return {"prompts": 0,
            "fired": {n: 0 for n in names if not str(n).startswith("__")},
            "flags": [n for n in names if str(n).startswith("__")]}


def main() -> int:
    t0 = time.time()
    # utf-8-sig: some Windows pipe paths prepend a BOM, which json.load rejects
    data = json.loads(sys.stdin.buffer.read().decode("utf-8-sig"))
    prompt = (data.get("user_input") or data.get("prompt") or "").strip()
    # Claude Code sends a UUID; sanitize anyway since this lands in a DB key.
    session_id = re.sub(r"[^A-Za-z0-9_-]", "_", str(data.get("session_id", "unknown")))[:64]

    def _done(outcome: str, reason: str = "") -> int:
        """Every exit logs one observability row (SIMP-D2-038) — fail-open."""
        hook_state.log_event("subconscious_recall", session_id, "invocation", outcome,
                             reason=reason, duration_ms=int((time.time() - t0) * 1000))
        return 0

    if not prompt or prompt.startswith("/") or len(prompt.split()) < MIN_PROMPT_WORDS:
        return _done("skipped", "short-or-command-prompt")
    if hook_state.is_task_notification(prompt):
        # A finished subagent's report, not the user's words (SIMP-D2-020).
        return _done("skipped", "task-notification")
    if hook_state.is_harness_prompt(prompt):
        # The harness's own auto-continuation text, as memory_recall skips it (SIMP-D2-148).
        return _done("skipped", "harness-prompt")
    if not INDEX_PATH.exists():
        return _done("skipped", "no-index")
    index = json.loads(INDEX_PATH.read_text(encoding="utf-8"))
    stale_note = _staleness_note(index)

    state = _load_state(hook_state.get_state("subconscious_recall", session_id, default=None))
    state["prompts"] += 1  # eligible prompts only (short/command prompts returned above)
    fired = state["fired"]

    candidates = [p for p in index["pieces"]
                  if p["name"] not in fired or state["prompts"] - fired[p["name"]] >= COOLDOWN_PROMPTS]
    if not candidates:
        hook_state.set_state("subconscious_recall", session_id, state)
        return _done("skipped", "all-pieces-cooling")

    prompt_norm = normalize(prompt)
    scored = []
    for order, p in enumerate(candidates):
        hits = matched_keywords(prompt_norm, p["keywords"])
        if hits:
            scored.append((len(hits), -order, p, hits))

    if not scored:
        hook_state.set_state("subconscious_recall", session_id, state)
        return _done("skipped", "no-match")
    scored.sort(key=lambda t: (t[0], t[1]), reverse=True)
    chosen = scored[:MAX_PIECES]

    context = (PREAMBLE + "\n\n---\n\n".join(p["text"] for _, _, p, _ in chosen)
               + stale_note + "\n</subconscious>")
    print(json.dumps({
        "systemMessage": "[subconscious: " + ", ".join(p["name"] for _, _, p, _ in chosen) + "]",
        "hookSpecificOutput": {
            "hookEventName": "UserPromptSubmit",
            "additionalContext": context,
        }
    }))

    for _, _, p, _ in chosen:
        fired[p["name"]] = state["prompts"]
    hook_state.set_state("subconscious_recall", session_id, state)
    return _done("fired", ",".join(f"{p['name']}[{'|'.join(hits)}]" for _, _, p, hits in chosen))


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        sys.exit(0)  # fail-open, always
