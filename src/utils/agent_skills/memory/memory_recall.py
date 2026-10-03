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
from datetime import datetime, timedelta, timezone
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
EVENT_MAX_AGE_DAYS = 14    # older session-progress events are history: 29% of injections, mostly noise (SIMP-D2-133)
MIN_PROMPT_WORDS = 5       # "ok", "yes do that" never trigger
MIN_BM25 = 0.35            # normalized BM25 floor (share of the best possible score)
STRONG_BM25 = 0.6          # BM25 alone selects at this level (no embedding needed)
MIN_HITS = 2               # distinct SIGNAL tokens of the prompt an entry must contain (SIMP-D2-077)
MIN_COVERAGE = 0.34        # ...and that overlap as a share of the prompt's signal tokens (SIMP-D2-092)
STRONG_COVERAGE = 0.4      # keyword-only selection (no embedding) keeps a stricter bar, deliberately
MIN_EMBED_TOKENS = 4       # below this many signal tokens the prompt embedding is skipped (logged)
NOISE_DF_SHARE = 0.20      # a token in >= this share of the pool carries no signal for that pool...
NOISE_DF_MIN_POOL = 20     # ...once the pool is big enough for document frequency to mean anything

# Signal tokens (SIMP-D2-092): the floor and coverage are computed over content
# tokens minus (a) BRAIN_NOISE — workflow vocabulary that appears in almost
# every entry and names no topic ('lets work on ticket 092' fired on 'work' +
# 'ticket'); (b) pool noise — tokens in >= NOISE_DF_SHARE of the candidate
# pool, recomputed per call (on this DB: d2, 2026, user, session, project,
# town, anml ...); (c) pure digits and tokens shorter than 3 chars. Because
# noise is dropped from the prompt too, the denominator shrinks: the effective
# rule is hits >= max(MIN_HITS, ceil(signal / 3)) — a 2-signal prompt needs
# both words, 3-5 need 2 hits, 6-8 need 3, 9-11 need 4. MIN_HITS binds on short
# prompts, MIN_COVERAGE on long ones. Standalone list: conversation_db's
# KEYWORD_NOISE is harness vocabulary for session keywords, not this.
# Considered and left out: 'claude' (DF 0.15 here; discriminates hook prompts).
BRAIN_NOISE = frozenset("""
ticket tickets memory memories context evidence work session sessions project projects
user users branch commit commits code file files hook hooks simplex simplex_mind
""".split())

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
# Cosine floor calibrated 2026-09-06 on the develop pool (global scope, importance
# >= 6, 129 entries, bge-small): unrelated prompts top out at 0.63, paraphrases of
# real entries score 0.72-0.83 (SIMP-D2-092). 0.55 admitted #35/#38 for
# "is there a way to trigger garbage collection?" with zero shared tokens.
MIN_COSINE = 0.70          # semantic rescue floor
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
        # Read-only means this hook never migrates: a DB no writer has touched
        # since v4 shipped lacks authored_at/context columns until the next
        # get_connection() — select what exists (SIMP-D2-093).
        have = {r[1] for r in con.execute("PRAGMA table_info(memory_entries)").fetchall()}
        optional = [c for c in ("authored_at", "context") if c in have]
        cols = ", ".join(["id", "type", "content", "importance", "scope", "created_at", *optional, "embedding"])
        rows = con.execute(
            f"SELECT {cols} FROM memory_entries WHERE {pred_sql} AND importance >= ?",
            [*pred_params, MIN_IMPORTANCE],
        ).fetchall()
    finally:
        con.close()
    stale_before = (datetime.now(timezone.utc) - timedelta(days=EVENT_MAX_AGE_DAYS)).strftime("%Y-%m-%d %H:%M:%S")
    return [dict(r) for r in rows if r["id"] not in injected
            and not (r["type"] == "event" and _decided_at(dict(r)) < stale_before)]


def content_tokens(text: str) -> list:
    """tokenize() minus stopwords — the words that can carry topical signal."""
    return [t for t in tokenize(text) if t not in STOPWORDS]


def pool_noise(entries: list) -> frozenset:
    """Tokens present in >= NOISE_DF_SHARE of the pool — no topical signal for
    THIS pool. Empty below NOISE_DF_MIN_POOL entries (document frequency over a
    handful of entries says nothing)."""
    n = len(entries)
    if n < NOISE_DF_MIN_POOL:
        return frozenset()
    df = Counter()
    for e in entries:
        df.update(set(content_tokens(e.get("content") or "")))
    return frozenset(t for t, c in df.items() if c / n >= NOISE_DF_SHARE)


def signal_tokens(text: str, noise: frozenset = frozenset()) -> list:
    """content_tokens() minus BRAIN_NOISE, minus the pool's noise, minus digits
    and tokens under 3 chars — the words that can name a topic (SIMP-D2-092)."""
    return [t for t in content_tokens(text)
            if len(t) > 2 and not t.isdigit() and t not in BRAIN_NOISE and t not in noise]


def bm25_scores(prompt: str, entries: list, noise: frozenset = frozenset()) -> dict:
    """{entry_id: normalized score in [0,1]} — the prompt's signal tokens
    against each entry, normalized by the best score in the pool (stable
    ranking across DB sizes) but ONLY for entries that clear the absolute
    overlap floor: >= MIN_HITS distinct signal tokens present and coverage
    >= MIN_COVERAGE (SIMP-D2-077, tightened by SIMP-D2-092). Entries below the
    floor get no score."""
    q = signal_tokens(prompt, noise)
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


def coverage(prompt: str, entry: dict, noise: frozenset = frozenset()) -> float:
    """Share of the prompt's signal tokens present in the entry."""
    q = set(signal_tokens(prompt, noise))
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


def _entry_cosine(vec: list, entry: dict) -> float:
    if vec is None or not entry.get("embedding"):
        return 0.0
    try:
        try:
            from .embed_memory import bytes_to_embedding
        except ImportError:
            from embed_memory import bytes_to_embedding
        return _cosine(vec, bytes_to_embedding(entry["embedding"]))
    except Exception:
        return 0.0


def analyse(prompt: str, entries: list, embed=None) -> dict:
    """Score every candidate and say why. Returns
    {rows, signal, dropped, noise, embed} where rows is a list of
    {entry, bm25, cov, cos, score, path, shared, admitted} — path is 'kw'
    (keyword floor + strong), 'combined' (keyword floor + blended score), 'emb'
    (cosine rescue) or 'none'; admitted marks the final MAX_ENTRIES. embed is
    'ran', 'unavailable', 'skipped(strong-keywords)' or 'skipped(signal=N)'.
    Pure function of its inputs: no state, no DB writes."""
    noise = pool_noise(entries)
    q = signal_tokens(prompt, noise)
    qset = set(q)
    dropped = sorted(set(content_tokens(prompt)) - qset)
    bm = bm25_scores(prompt, entries, noise)
    rows = []
    for e in entries:
        shared = sorted(qset & set(tokenize(e.get("content") or "")))
        rows.append({"entry": e, "bm25": bm.get(e["id"], 0.0),
                     "cov": len(shared) / len(qset) if qset else 0.0,
                     "cos": 0.0, "score": 0.0, "path": "none", "shared": shared, "admitted": False})

    def kw_strong(r):
        return r["bm25"] >= STRONG_BM25 and r["cov"] >= STRONG_COVERAGE

    strong = [r for r in rows if kw_strong(r)]
    if len(strong) >= MAX_ENTRIES:
        vec, embed_state = None, "skipped(strong-keywords)"
    elif len(q) < MIN_EMBED_TOKENS:
        vec, embed_state = None, f"skipped(signal={len(q)})"
    else:
        vec = (embed or _prompt_embedding)(prompt)  # resolved at call time (monkeypatchable)
        embed_state = "ran" if vec is not None else "unavailable"

    for r in rows:
        b = r["bm25"]
        r["cos"] = c = _entry_cosine(vec, r["entry"])
        if vec is None:
            r["score"] = b
            if kw_strong(r) or b >= MIN_BM25:
                r["path"] = "kw"
        else:
            r["score"] = 0.6 * b + 0.4 * c
            if kw_strong(r):
                r["path"] = "kw"
            elif b >= MIN_BM25 and r["score"] >= MIN_COMBINED:
                r["path"] = "combined"
            elif c >= MIN_COSINE:
                r["path"] = "emb"
    # Exact ties break toward the more recently decided entry (SIMP-D2-093;
    # MemPalace's authored_at tie-break): fresher fact wins on equal evidence.
    rows.sort(key=lambda r: (r["path"] != "none", r["score"], r["entry"].get("importance", 0), r["cov"],
                             _decided_at(r["entry"])),
              reverse=True)
    for r in [r for r in rows if r["path"] != "none"][:MAX_ENTRIES]:
        r["admitted"] = True
    return {"rows": rows, "signal": q, "dropped": dropped, "noise": noise, "embed": embed_state}


def rank(prompt: str, entries: list, embed=None) -> list:
    """Every candidate with its scores and verdict (see analyse), admitted first."""
    return analyse(prompt, entries, embed)["rows"]


def select(prompt: str, entries: list, embed=None) -> list:
    """Up to MAX_ENTRIES (entry, score) tuples — the hook's view of rank()."""
    return [(r["entry"], r["score"]) for r in rank(prompt, entries, embed) if r["admitted"]]


def _verdict(r: dict) -> str:
    return (f"#{r['entry']['id']} {r['path']} b={r['bm25']:.2f} cov={r['cov']:.2f} c={r['cos']:.2f}")


def _reason(result: dict) -> str:
    """hook_events reason: what was admitted by which path at which scores, or
    the best rejected candidate — so a miss is diagnosable from hooks.db alone."""
    admitted = [r for r in result["rows"] if r["admitted"]]
    tail = f"signal={len(result['signal'])} emb={result['embed']}"
    if admitted:
        return "; ".join(_verdict(r) for r in admitted) + (f" | {tail}" if result["embed"].startswith("skipped(signal") else "")
    if result["rows"]:
        best = max(result["rows"], key=lambda r: (r["score"], r["cov"], r["cos"]))
        return f"no-match best={_verdict(best)} {tail}"
    return f"no-match {tail}"


def explain(prompt: str) -> int:
    """`--explain "<prompt>"`: replay the hook's decision for a prompt against the
    current pool and print every verdict. Read-only — no hooks.db row, no
    access bookkeeping, no session throttle."""
    pool = candidates(set())
    result = analyse(prompt, pool)
    rows = result["rows"]
    embedded = sum(1 for e in pool if e.get("embedding"))
    noise = sorted(result["noise"])
    print(f"pool: {len(pool)} candidates ({embedded} with embeddings); "
          f"pool-noise tokens: {len(noise)}" + (f" ({', '.join(noise[:12])}{', ...' if len(noise) > 12 else ''})" if noise else ""))
    print(f"prompt: {prompt}")
    print(f"signal tokens: {', '.join(result['signal']) or '(none)'}")
    print(f"dropped (noise/digits/short): {', '.join(result['dropped']) or '-'}")
    print(f"emb={result['embed']}  floors: hits>={MIN_HITS} cov>={MIN_COVERAGE} cos>={MIN_COSINE} "
          f"bm25>={MIN_BM25} combined>={MIN_COMBINED}")
    admitted = [r for r in rows if r["admitted"]]
    print("ADMITTED:")
    for r in admitted:
        print(f"  {_verdict(r)}  shared: {', '.join(r['shared']) or '-'}")
    if not admitted:
        print("  (none)")
    rejected = [r for r in rows if not r["admitted"]]
    rejected.sort(key=lambda r: (r["score"], r["cov"], r["cos"]), reverse=True)
    print("REJECTED (top 3):")
    for r in rejected[:3]:
        print(f"  {_verdict(r)}  shared: {', '.join(r['shared']) or '-'}")
    if not rejected:
        print("  (none)")
    return 0


def _decided_at(entry: dict) -> str:
    """authored_at when present, else created_at (SIMP-D2-093)."""
    return str(entry.get("authored_at") or entry.get("created_at") or "")


_SUPERSEDES = re.compile(r"supersedes #(\d+)")


def _render(entry: dict) -> str:
    content = (entry.get("content") or "").strip()
    if len(content) > ENTRY_CHARS:
        content = content[:ENTRY_CHARS - 3] + "..."
    head = (f"#{entry['id']} [{entry.get('type')}, importance {entry.get('importance')}, "
            f"scope {entry.get('scope')}, recorded {_decided_at(entry)[:10]}]")
    olds = _SUPERSEDES.findall(entry.get("context") or "")
    if olds:  # the older rule is retired — say so, or a stale memory of it may win
        head += " (supersedes #" + ", #".join(olds) + " — the earlier entry is retired)"
    return f"{head}\n{content}"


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


USAGE = (
    'usage: memory_recall.py --explain "<prompt>"   (simplex memory explain "<prompt>")\n'
    "       replays the recall decision for a prompt read-only: signal tokens, then every\n"
    "       candidate ADMITTED/REJECTED with its scores. Without --explain the script is\n"
    "       the UserPromptSubmit hook and reads the hook payload from stdin."
)


def main() -> int:
    argv = sys.argv[1:]
    if "--help" in argv or "-h" in argv:
        # Answered before any DB access: `simplex memory explain --help` used to
        # explain the literal prompt "--help", which opens memory.db read-only and
        # crashes on a checkout that has none (SIMP-D2-113).
        print(USAGE)
        return 0
    if "--explain" in argv:
        words = argv[argv.index("--explain") + 1:]
        if not words:
            print(USAGE, file=sys.stderr)
            return 2
        return explain(" ".join(words))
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
    if hook_state.is_task_notification(prompt):
        # A finished subagent's report, not the user's words (SIMP-D2-020).
        return _done("skipped", "task-notification")
    if hook_state.is_harness_prompt(prompt):
        return _done("skipped", "harness-prompt")

    state = hook_state.get_state("memory_recall", session_id, default={}) or {}
    injected = set(state.get("injected", []))

    try:
        pool = candidates(injected)
        result = analyse(prompt, pool)
        chosen = [(r["entry"], r["score"]) for r in result["rows"] if r["admitted"]]
    except Exception as e:
        if not state.get("degraded_reported"):
            state["degraded_reported"] = True
            hook_state.set_state("memory_recall", session_id, state)
            print(json.dumps({"systemMessage":
                              f"[memory-recall degraded: {type(e).__name__}: {e} — run doctor.py]"}))
        return _done("degraded", type(e).__name__)

    if not chosen:
        return _done("skipped", _reason(result))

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
    return _done("fired", _reason(result))


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        sys.exit(0)  # fail-open, always
