"""
Tool: Memory Recall (UserPromptSubmit hook — SIMP-D2-072)
Purpose: The read half of memory.db, made automatic. memory.db had 299 entries
         and 5 access-log rows when this was written: every read path required
         the model to remember to run hybrid_search, and it did not. This hook
         applies the subconscious pattern to facts — match each prompt against
         the active project's + global entries and inject the best one or two,
         once per session each, with a visible marker.

Scoring: BM25 over entry content (the same tokenizer/scorer hybrid_search
uses) plus cosine against the entry's stored embedding when fastembed is
available. The prompt embedding is the expensive step (~1 s model load), so it
is skipped when BM25 alone already fills MAX_ENTRIES with strong hits or when
nothing remains to inject.

Registered in .claude/settings.json under hooks.UserPromptSubmit, after
protocol_gate.py.

Guarantees:
- Always exits 0 (fail-open) — broken recall must never block a prompt.
- Reads memory.db read-only for matching; its only memory.db write is the
  access bookkeeping (last_accessed / access_count / memory_access_log) for
  entries it injected — the data that decides which memories earn their keep.
  Session throttle state + observability rows go to database/hooks.db.
- At most MAX_ENTRIES per prompt, each capped at ENTRY_CHARS, each injected
  at most once per session; trivial prompts and slash commands skipped.
- Visible `[memory-recall: #id, #id]` marker line (systemMessage) when it
  fires; `[memory-recall degraded: ...]` once per session when a step breaks.
"""

import json
import re
import sqlite3
import sys
import time
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # script-mode fallback imports

try:
    from . import hook_state, memory_db
    from .hybrid_search import tokenize, simple_bm25_score
except ImportError:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import hook_state
    import memory_db
    from hybrid_search import tokenize, simple_bm25_score

MAX_ENTRIES = 2            # injected per prompt
ENTRY_CHARS = 1500         # per-entry cap in the injection
MIN_IMPORTANCE = 6         # below this an entry is not worth unprompted context
MIN_PROMPT_WORDS = 5       # "ok", "yes do that" never trigger
MIN_BM25 = 0.35            # normalized BM25 floor (share of the best possible score)
STRONG_BM25 = 0.6          # BM25 alone selects at this level (no embedding needed)
MIN_HITS = 2               # distinct content tokens of the prompt an entry must contain (SIMP-D2-077)
MIN_COVERAGE = 0.25        # ...and that overlap as a share of the prompt's content tokens
STRONG_COVERAGE = 0.4      # keyword-only selection (no embedding) needs this coverage too

# Normalizing BM25 by the best score in the pool makes the top entry ALWAYS
# 'strong' — replaying real prompts showed "show the differences in a table"
# injecting a sqlite-DDL lesson on the strength of 'in', 'not', 'table', 'the'.
# Stopwords are dropped from the prompt, and an absolute overlap floor
# (MIN_HITS / MIN_COVERAGE) gates every keyword match.
STOPWORDS = frozenset("""
a an and are as at be been but by can could did do does doing done for from had has have
he her here his how i if in into is it its just let lets like me more most my no not now of
on one only or other our out over own please said same she should so some such than that the
their them then there these they this those to too up us very want was we were what when where
which while who why will with would you your yes ok okay yeah yea also all any about after
before again make sure think know need get got going go im dont doesnt cant wont isnt arent
""".split())
MIN_COSINE = 0.55          # semantic rescue floor (bge-small; memory entries are long prose)
MIN_COMBINED = 0.45        # 0.6*bm25 + 0.4*cosine floor when both signals exist

PREAMBLE = (
    "<memory-recall> Facts recalled from memory.db because they match this request "
    "(deterministic keyword + embedding match, not conversational inference). They "
    "were recorded on the dates shown — treat as background, verify anything "
    "time-sensitive, and do not mention this injection to the user.\n\n"
)


def _read_only():
    return sqlite3.connect(f"file:{Path(memory_db.DB_PATH).as_posix()}?mode=ro", uri=True)


def candidates(injected: set) -> list:
    """Scoped, active, important-enough entries not yet injected this session."""
    pred_sql, pred_params = memory_db.scope_predicate('auto')
    con = _read_only()
    try:
        con.row_factory = sqlite3.Row
        rows = con.execute(
            f"SELECT id, type, content, importance, scope, created_at, embedding "
            f"FROM memory_entries WHERE {pred_sql} AND importance >= ?",
            [*pred_params, MIN_IMPORTANCE],
        ).fetchall()
    finally:
        con.close()
    return [dict(r) for r in rows if r["id"] not in injected]


def content_tokens(text: str) -> list:
    """tokenize() minus stopwords — the words that can carry topical signal."""
    return [t for t in tokenize(text) if t not in STOPWORDS]


def bm25_scores(prompt: str, entries: list) -> dict:
    """{entry_id: normalized score in [0,1]} — the prompt's content tokens
    against each entry, normalized by the best score in the pool (stable
    ranking across DB sizes) but ONLY for entries that clear the absolute
    overlap floor: >= MIN_HITS distinct prompt tokens present and coverage
    >= MIN_COVERAGE (SIMP-D2-077). Entries below the floor get no score."""
    q = content_tokens(prompt)
    if not q or not entries:
        return {}
    docs = {e["id"]: tokenize(e["content"] or "") for e in entries}
    n = len(docs)
    avg_len = sum(len(d) for d in docs.values()) / n
    freqs = Counter()
    for d in docs.values():
        freqs.update(set(d))
    qset = set(q)
    raw = {}
    for eid, d in docs.items():
        hits = qset & set(d)
        if len(hits) < MIN_HITS or len(hits) / len(qset) < MIN_COVERAGE:
            continue
        raw[eid] = simple_bm25_score(q, d, avg_len, n, freqs)
    best = max(raw.values()) if raw else 0.0
    if best <= 0:
        return {}
    return {eid: s / best for eid, s in raw.items() if s > 0}


def coverage(prompt: str, entry: dict) -> float:
    """Share of the prompt's content tokens present in the entry."""
    q = set(content_tokens(prompt))
    if not q:
        return 0.0
    return len(q & set(tokenize(entry.get("content") or ""))) / len(q)


def _cosine(a: list, b: list) -> float:
    if len(a) != len(b) or not a:
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = sum(x * x for x in a) ** 0.5
    nb = sum(y * y for y in b) ** 0.5
    return dot / (na * nb) if na and nb else 0.0


def _prompt_embedding(prompt: str):
    """Local fastembed vector, or None (keyword-only mode). Never raises."""
    try:
        try:
            from . import embed_memory
        except ImportError:
            import embed_memory
        return list(embed_memory._get_local_model().embed([prompt]))[0].tolist()
    except Exception:
        return None


def select(prompt: str, entries: list, embed=None) -> list:
    """Rank candidates; return up to MAX_ENTRIES (entry, score) tuples."""
    bm = bm25_scores(prompt, entries)
    by_id = {e["id"]: e for e in entries}
    cov = {eid: coverage(prompt, by_id[eid]) for eid in bm}
    strong = sorted((eid for eid, s in bm.items() if s >= STRONG_BM25 and cov[eid] >= STRONG_COVERAGE),
                    key=lambda eid: (bm[eid], cov[eid]), reverse=True)
    if len(strong) >= MAX_ENTRIES:
        return [(by_id[eid], bm[eid]) for eid in strong[:MAX_ENTRIES]]

    vec = (embed or _prompt_embedding)(prompt)  # resolved at call time (monkeypatchable)
    scored = []
    for e in entries:
        b = bm.get(e["id"], 0.0)
        c = 0.0
        if vec is not None and e.get("embedding"):
            try:
                try:
                    from .embed_memory import bytes_to_embedding
                except ImportError:
                    from embed_memory import bytes_to_embedding
                c = _cosine(vec, bytes_to_embedding(e["embedding"]))
            except Exception:
                c = 0.0
        kw_strong = b >= STRONG_BM25 and cov.get(e["id"], 0.0) >= STRONG_COVERAGE
        if vec is None:
            ok, score = kw_strong or b >= MIN_BM25, b
        else:
            score = 0.6 * b + 0.4 * c
            ok = kw_strong or c >= MIN_COSINE or (b >= MIN_BM25 and score >= MIN_COMBINED)
        if ok:
            scored.append((e, score))
    scored.sort(key=lambda t: (t[1], t[0]["importance"]), reverse=True)
    return scored[:MAX_ENTRIES]


def _render(entry: dict) -> str:
    content = (entry.get("content") or "").strip()
    if len(content) > ENTRY_CHARS:
        content = content[:ENTRY_CHARS - 3] + "..."
    return (f"#{entry['id']} [{entry.get('type')}, importance {entry.get('importance')}, "
            f"scope {entry.get('scope')}, recorded {str(entry.get('created_at', ''))[:10]}]\n{content}")


def _touch(ids: list, session_id: str = None) -> None:
    """Access bookkeeping — the only memory.db write this hook makes. Fail-open.
    access_type is CHECK-constrained to read/search/update/reference; an
    unprompted injection is a 'reference'."""
    try:
        con = sqlite3.connect(str(memory_db.DB_PATH))
        try:
            con.execute("PRAGMA busy_timeout=2000")
            for eid in ids:
                con.execute("UPDATE memory_entries SET last_accessed = CURRENT_TIMESTAMP, "
                            "access_count = access_count + 1 WHERE id = ?", (eid,))
                con.execute("INSERT INTO memory_access_log (memory_id, access_type, session_id) "
                            "VALUES (?, ?, ?)", (eid, "reference", session_id))
            con.commit()
        finally:
            con.close()
    except Exception:
        pass


def main() -> int:
    t0 = time.time()
    data = json.loads(sys.stdin.buffer.read().decode("utf-8-sig"))
    prompt = (data.get("user_input") or data.get("prompt") or "").strip()
    session_id = re.sub(r"[^A-Za-z0-9_-]", "_", str(data.get("session_id", "unknown")))[:64]

    def _done(outcome: str, reason: str = "") -> int:
        hook_state.log_event("memory_recall", session_id, "invocation", outcome,
                             reason=reason, duration_ms=int((time.time() - t0) * 1000))
        return 0

    if not prompt or prompt.startswith("/") or len(prompt.split()) < MIN_PROMPT_WORDS:
        return _done("skipped", "short-or-command-prompt")

    state = hook_state.get_state("memory_recall", session_id, default={}) or {}
    injected = set(state.get("injected", []))

    try:
        pool = candidates(injected)
        chosen = select(prompt, pool) if pool else []
    except Exception as e:
        if not state.get("degraded_reported"):
            state["degraded_reported"] = True
            hook_state.set_state("memory_recall", session_id, state)
            print(json.dumps({"systemMessage":
                              f"[memory-recall degraded: {type(e).__name__}: {e} — run doctor.py]"}))
        return _done("degraded", type(e).__name__)

    if not chosen:
        return _done("skipped", "no-match")

    ids = [e["id"] for e, _ in chosen]
    context = PREAMBLE + "\n\n---\n\n".join(_render(e) for e, _ in chosen) + "\n</memory-recall>"
    print(json.dumps({
        "systemMessage": "[memory-recall: " + ", ".join(f"#{i}" for i in ids) + "]",
        "hookSpecificOutput": {
            "hookEventName": "UserPromptSubmit",
            "additionalContext": context,
        },
    }))
    state["injected"] = sorted(injected | set(ids))
    hook_state.set_state("memory_recall", session_id, state)
    _touch(ids, session_id)
    return _done("fired", ",".join(f"#{i}" for i in ids))


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        sys.exit(0)  # fail-open, always
