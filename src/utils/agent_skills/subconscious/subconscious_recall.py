"""
Tool: Subconscious Recall (UserPromptSubmit hook)
Purpose: The trigger half of the subconscious. Claude Code pipes each user
         prompt to this script; it matches the prompt against the piece index
         (keywords fast-path + embedding cosine) and, when the topic applies,
         injects the matching philosophy piece(s) as additional context.
         Philosophy costs context only when it's relevant.

Registered in .claude/settings.json under hooks.UserPromptSubmit.

Guarantees:
- Always exits 0 — a broken subconscious must never block a prompt (fail-open).
- Cooldown dedup (SIMP-D2-074): a piece re-arms COOLDOWN_PROMPTS eligible
  prompts after it last fired, instead of once per session — 30-day telemetry
  showed 366 of 651 prompts skipped as 'all pieces injected' because a 10-piece
  library at 2 per prompt exhausts itself ~5 prompts into a long session.
  Durable state in database/hooks.db keyed by session_id (SIMP-D2-038); every
  invocation also logs an outcome+duration event there for observability.
- Latency: the prompt embedding (~1 s model load) is computed only when keyword
  hits leave room for a semantic rescue — with MAX_PIECES keyword matches
  already in hand the embedding cannot change the outcome and is skipped.
- Skips trivial prompts (short confirmations) and slash commands.
- At most MAX_PIECES pieces per prompt, well under the 10k injection cap.
- Prints a visible `[subconscious: <piece names>]` marker line (systemMessage)
  so the user can see in the terminal when pieces fire (SIMP-D2-019).

Tuning knobs are the constants below; SEMANTIC_THRESHOLD is the main one.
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

SEMANTIC_THRESHOLD = 0.70   # cosine floor for embedding-only matches.
# Calibrated 2026-07-15 against bge-small's narrow range: unrelated prompts
# score ~0.45-0.51, topical ones ~0.60-0.69 across MANY pieces — an absolute
# bar below 0.70 lets second-tier pieces leak in on every reasoning-flavored
# prompt. Keywords are the primary trigger; semantic only rescues near-twins.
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


def keyword_hits(prompt_norm: str, keywords: list) -> int:
    """Count keyword matches against a normalize()d prompt. Single words match
    as word-prefixes ("verify" catches "verifying"); phrases as substrings of
    the normalized text ("double check" catches "double-checking")."""
    hits = 0
    for kw in keywords:
        kw = normalize(kw)
        if not kw:
            continue
        if " " in kw:
            if kw in prompt_norm:
                hits += 1
        elif re.search(rf"\b{re.escape(kw)}\w*", prompt_norm):
            hits += 1
    return hits


def cosine(a: list, b: list) -> float:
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
        sources = list(PIECES_DIR.glob("*.md"))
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


def _embed(prompt: str):
    """Local fastembed vector for the prompt, or None (keyword-only mode)."""
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "memory"))
        import embed_memory
        return list(embed_memory._get_local_model().embed([prompt]))[0].tolist()
    except Exception:
        return None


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
    if not INDEX_PATH.exists():
        return _done("skipped", "no-index")
    index = json.loads(INDEX_PATH.read_text(encoding="utf-8"))
    stale_note = _staleness_note(index)

    state = _load_state(hook_state.get_state("subconscious_recall", session_id, default=None))
    state["prompts"] += 1  # eligible prompts only (short/command prompts returned above)
    fired = state["fired"]
    flags = set(state["flags"])

    candidates = [p for p in index["pieces"]
                  if p["name"] not in fired or state["prompts"] - fired[p["name"]] >= COOLDOWN_PROMPTS]
    if not candidates:
        hook_state.set_state("subconscious_recall", session_id, state)
        return _done("skipped", "all-pieces-cooling")

    prompt_norm = normalize(prompt)
    scored = []
    kw_scores = {p["name"]: keyword_hits(prompt_norm, p["keywords"]) for p in candidates}

    # Embed the prompt only if it could change the outcome: keyword hits alone
    # select, cosine ranks them and rescues synonym phrasings — but once
    # MAX_PIECES keyword matches exist, no rescue can enter the top set, so the
    # ~1 s model load is pure latency and is skipped (SIMP-D2-074).
    prompt_emb = None
    if sum(1 for v in kw_scores.values() if v >= 1) < MAX_PIECES:
        prompt_emb = _embed(prompt)

    # Index built with a different embedding model → every cosine would be
    # garbage. Drop to keyword-only mode, visibly, once per session. (SIMP-D2-034)
    degraded = ""
    if prompt_emb and candidates and len(candidates[0].get("embedding", [])) != len(prompt_emb):
        prompt_emb = None
        if "__dim_mismatch_warned__" not in flags:
            flags.add("__dim_mismatch_warned__")
            degraded = ("[subconscious degraded: index embedding dimension != model — "
                        "semantic rescue off; run subconscious_index.py]")

    for p in candidates:
        kw = kw_scores[p["name"]]
        sem = cosine(prompt_emb, p["embedding"]) if prompt_emb else 0.0
        if kw >= 1 or sem >= SEMANTIC_THRESHOLD:
            scored.append((kw, sem, p))

    state["flags"] = sorted(flags)
    if not scored:
        hook_state.set_state("subconscious_recall", session_id, state)
        if degraded:
            print(json.dumps({"systemMessage": degraded}))
            return _done("degraded", "embedding-dim-mismatch")
        return _done("skipped", "no-match")
    scored.sort(key=lambda t: (t[0], t[1]), reverse=True)
    chosen = [p for _, _, p in scored[:MAX_PIECES]]

    context = (PREAMBLE + "\n\n---\n\n".join(p["text"] for p in chosen)
               + stale_note + "\n</subconscious>")
    print(json.dumps({
        "systemMessage": ("[subconscious: " + ", ".join(p["name"] for p in chosen) + "]"
                          + (" " + degraded if degraded else "")),
        "hookSpecificOutput": {
            "hookEventName": "UserPromptSubmit",
            "additionalContext": context,
        }
    }))

    for p in chosen:
        fired[p["name"]] = state["prompts"]
    hook_state.set_state("subconscious_recall", session_id, state)
    return _done("degraded" if degraded else "fired", ",".join(p["name"] for p in chosen))


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        sys.exit(0)  # fail-open, always
