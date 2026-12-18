"""
Tool: Memory Recall (UserPromptSubmit hook — SIMP-D2-072)
Purpose: The read half of memory.db, made automatic. memory.db had 299 entries
         and 5 access-log rows when this was written: every read path required
         the model to remember to run hybrid_search, and it did not. This hook
         matches each prompt against the entries of every scope, the active
         project's first, then 'you', then the other projects (SIMP-D1-180),
         and injects the best few, once per session each, with a visible
         marker.

Scoring (SIMP-L3-033): the situation — the prompt, the last three turns of the
conversation and the tickets in play — walks the memory tree
(memory_tree.walk): memories under the nodes it lights form the sorted tier,
admitted at memory_tree.SHOW_FLOOR. Memories under a scope's unsorted node or
under no node at all form the unsorted tier, matched the old way (analyse():
BM25 over entry content, the tokenizer/scorer hybrid_search uses, plus cosine
against the entry's stored embedding) and only when the best sorted score is
below memory_tree.UNSORTED_GATE (memory #221). The prompt embedding is the
expensive step (~1 s model load); it is skipped for prompts with fewer than
MIN_EMBED_TOKENS signal tokens.

Registered in .claude/settings.json under hooks.UserPromptSubmit, after
protocol_gate.py.

Guarantees:
- Always exits 0 (fail-open) — broken recall must never block a prompt.
- Reads memory.db read-only for matching; its only memory.db write is the
  access bookkeeping (last_accessed / access_count / memory_access_log) for
  entries it injected — the data that decides which memories earn their keep.
  Session throttle state + observability rows go to database/hooks.db, with
  one recall_log row per decision (SIMP-L3-030) for `--explain --eval`.
- At most MAX_ENTRIES per prompt and about MAX_CHARS in all, each capped at
  ENTRY_CHARS and shown with its tree path and ticket ids, each injected at
  most once per session; trivial prompts and slash commands skipped.
- Visible `[memory-recall: SIMP-M-D1-530 topic, USER-M-D1-012 topic]` marker line (systemMessage)
  when it fires, the topic the last segment of the entry's tree path
  (SIMP-D1-175); `[memory-recall degraded: ...]` once per session when a step
  breaks.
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
    from . import hook_state, memory_audit, memory_db
    from .hybrid_search import tokenize, simple_bm25_score
except ImportError:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import hook_state
    import memory_audit
    import memory_db
    from hybrid_search import tokenize, simple_bm25_score

try:
    from .. import project_resolver
except ImportError:
    import project_resolver
try:
    from .._common import connect_db
except ImportError:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from _common import connect_db

MAX_ENTRIES = 4            # injected per prompt
MAX_CHARS = 4000           # ...and about this many characters of entries in all (SIMP-L3-033)
MAX_PER_NODE = 2           # ...and at most this many sorted memories per tree node (memory #226)
ENTRY_CHARS = 1500         # per-entry cap in the injection
MARKER_TOPIC_CHARS = 40    # a longer topic on the marker line is cut to 39 characters + '…' (SIMP-D1-175)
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
    "time-sensitive, and do not mention this injection to the user. Each entry's path "
    "line is where it sits in the memory tree; the ticket ids beside it are where its "
    "details are.\n\n"
)

PREAMBLE_AUDIT = (
    "<memory-recall> Facts recalled from memory.db because they match this request "
    "(deterministic keyword + embedding match, not conversational inference). They "
    "were recorded on the dates shown — treat as background and verify anything "
    "time-sensitive. Memory Audit is ON for this session (overrides normal silent "
    "recall): include these recalled entries in your Memory Audit proposal table at "
    "the end of your reply. Each entry's path line is where it sits in the memory "
    "tree; the ticket ids beside it are where its details are.\n\n"
)


def _read_only(path=None):
    """A read-only connection to one memory file (default memory_db.DB_PATH)."""
    return connect_db(f"file:{Path(memory_db.DB_PATH if path is None else path).as_posix()}?mode=ro", uri=True)


def _files(scopes=None) -> list:
    """The memory files a read of `scopes` opens (scope names, None every
    store; memory_db's layout decides, SIMP-D1-180): the combined layout's one
    file whether or not it exists (its open then fails as before the split),
    each existing store of those scopes in the split one."""
    return memory_db._read_files(None if scopes is None else list(scopes))


def _each_file(scopes=None):
    """(path, read-only connection) for every file of _files(scopes), each
    closed when the loop moves on. The hook fails open: in the split layout a
    store that cannot be opened is skipped, never a crash; the combined
    file's error is raised, as before the split."""
    split = memory_db.layout() == memory_db.SPLIT
    for path in _files(scopes):
        try:
            con = _read_only(path)
            con.execute("SELECT 1 FROM sqlite_master LIMIT 1")
        except sqlite3.Error:
            if not split:
                raise
            continue
        try:
            yield path, con
        finally:
            con.close()


# The recall pool spans every scope; the session's scope orders it (SIMP-D1-180).
POOL_SCOPE = '*'


def candidates(injected: set, scope: str = 'auto', now: datetime = None) -> list:
    """Scoped, active, important-enough entries not yet injected this session.
    scope is memory_db.scope_predicate's: 'auto' (the current branch), a project
    name, 'you', 'simplex_mind' or '*' (the recall pool, POOL_SCOPE). Events
    older than EVENT_MAX_AGE_DAYS before `now` (None = the current UTC time;
    the battery passes a case's time, SIMP-D1-098) are left out."""
    pred_sql, pred_params = memory_db.scope_predicate(scope)
    rows = []
    for _, con in _each_file(memory_db.visible_scopes(scope)):   # every store of the visible scopes
        con.row_factory = sqlite3.Row
        try:
            # Read-only means this hook never migrates: a DB no writer has touched
            # since v4 shipped lacks authored_at/context columns until the next
            # get_connection() — select what exists (SIMP-D2-093).
            have = {r[1] for r in con.execute("PRAGMA table_info(memory_entries)").fetchall()}
            optional = [c for c in ("authored_at", "context", "tags", "old_id") if c in have]
            cols = ", ".join(["id", "type", "content", "importance", "scope", "created_at", *optional, "embedding"])
            rows += con.execute(
                f"SELECT {cols} FROM memory_entries WHERE {pred_sql} AND importance >= ?",
                [*pred_params, MIN_IMPORTANCE],
            ).fetchall()
        except sqlite3.Error:
            if memory_db.layout() == memory_db.COMBINED:
                raise
    now = datetime.now(timezone.utc) if now is None else now
    stale_before = (now - timedelta(days=EVENT_MAX_AGE_DAYS)).strftime("%Y-%m-%d %H:%M:%S")
    return [dict(r) for r in rows if r["id"] not in injected
            and not (r["type"] == "event" and _decided_at(dict(r)) < stale_before)]


def content_tokens(text: str) -> list:
    """tokenize() minus stopwords — the words that can carry topical signal."""
    return [t for t in tokenize(text) if t not in STOPWORDS]


def pool_noise(entries: list, cfg=None) -> frozenset:
    """Tokens present in >= NOISE_DF_SHARE of the pool — no topical signal for
    THIS pool. Empty below NOISE_DF_MIN_POOL entries (document frequency over a
    handful of entries says nothing). Thresholds from `cfg` (None = LIVE)."""
    cfg = _tree().resolve_config(cfg)
    n = len(entries)
    if n < cfg.noise_df_min_pool:
        return frozenset()
    df = Counter()
    for e in entries:
        df.update(set(content_tokens(e.get("content") or "")))
    return frozenset(t for t, c in df.items() if c / n >= cfg.noise_df_share)


def signal_tokens(text: str, noise: frozenset = frozenset()) -> list:
    """content_tokens() minus BRAIN_NOISE, minus the pool's noise, minus digits
    and tokens under 3 chars — the words that can name a topic (SIMP-D2-092)."""
    return [t for t in content_tokens(text)
            if len(t) > 2 and not t.isdigit() and t not in BRAIN_NOISE and t not in noise]


def bm25_scores(prompt: str, entries: list, noise: frozenset = frozenset(), cfg=None) -> dict:
    """{entry_id: normalized score in [0,1]} — the prompt's signal tokens
    against each entry, normalized by the best score in the pool (stable
    ranking across DB sizes) but ONLY for entries that clear the absolute
    overlap floor: >= MIN_HITS distinct signal tokens present and coverage
    >= MIN_COVERAGE (SIMP-D2-077, tightened by SIMP-D2-092). Entries below the
    floor get no score. Floors from `cfg` (None = LIVE)."""
    cfg = _tree().resolve_config(cfg)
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
        if len(hits) < cfg.min_hits or len(hits) / len(qset) < cfg.min_coverage:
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


def analyse(prompt: str, entries: list, embed=None, cfg=None, scope: str = None, named=()) -> dict:
    """Score every candidate and say why. Returns
    {rows, signal, dropped, noise, embed} where rows is a list of
    {entry, bm25, cov, cos, score, path, shared, admitted} — path is 'kw'
    (keyword floor + strong), 'combined' (keyword floor + blended score), 'emb'
    (cosine rescue) or 'none'; admitted marks the final MAX_ENTRIES. embed is
    'ran', 'unavailable', 'skipped(strong-keywords)' or 'skipped(signal=N)'.
    With `scope` (the session's scope) each score is multiplied by
    memory_db.scope_weight(the entry's scope, scope, cfg, named), the factor
    its tree root gets (SIMP-D1-180), before the combined floor and the
    ranking read it. A memory that is not near (memory_db.scope_is_near: not
    the current scope, not named, not 'you') takes only the combined path,
    on that weighted score: bm25 >= min_bm25 and score >= min_combined, also
    without an embedding (review fix 4); the kw and emb shortcuts, which read
    the unweighted signals, are for near memories. Pure function of its
    inputs: no state, no DB writes. Floors and caps from `cfg` (None =
    LIVE)."""
    cfg = _tree().resolve_config(cfg)
    weights, nearness = {}, {}

    def weight(e):
        if scope is None:
            return 1.0
        key = e.get("scope")
        if key not in weights:
            weights[key] = memory_db.scope_weight(key, scope, cfg, named)
        return weights[key]

    def near(e):
        if scope is None:
            return True
        key = e.get("scope")
        if key not in nearness:
            nearness[key] = memory_db.scope_is_near(key, scope, cfg, named)
        return nearness[key]

    noise = pool_noise(entries, cfg)
    q = signal_tokens(prompt, noise)
    qset = set(q)
    dropped = sorted(set(content_tokens(prompt)) - qset)
    bm = bm25_scores(prompt, entries, noise, cfg)
    rows = []
    for e in entries:
        shared = sorted(qset & set(tokenize(e.get("content") or "")))
        rows.append({"entry": e, "bm25": bm.get(e["id"], 0.0),
                     "cov": len(shared) / len(qset) if qset else 0.0,
                     "cos": 0.0, "score": 0.0, "path": "none", "shared": shared, "admitted": False})

    def kw_strong(r):
        return near(r["entry"]) and r["bm25"] >= cfg.strong_bm25 and r["cov"] >= cfg.strong_coverage

    strong = [r for r in rows if kw_strong(r)]
    if len(strong) >= cfg.max_entries:
        vec, embed_state = None, "skipped(strong-keywords)"
    elif len(q) < cfg.min_embed_tokens:
        vec, embed_state = None, f"skipped(signal={len(q)})"
    else:
        vec = (embed or _prompt_embedding)(prompt)  # resolved at call time (monkeypatchable)
        embed_state = "ran" if vec is not None else "unavailable"

    for r in rows:
        b = r["bm25"]
        r["cos"] = c = _entry_cosine(vec, r["entry"])
        if vec is None:
            r["score"] = b * weight(r["entry"])
            if not near(r["entry"]):
                if b >= cfg.min_bm25 and r["score"] >= cfg.min_combined:
                    r["path"] = "combined"
            elif kw_strong(r) or b >= cfg.min_bm25:
                r["path"] = "kw"
        else:
            r["score"] = (0.6 * b + 0.4 * c) * weight(r["entry"])
            if kw_strong(r):
                r["path"] = "kw"
            elif b >= cfg.min_bm25 and r["score"] >= cfg.min_combined:
                r["path"] = "combined"
            elif c >= cfg.min_cosine and near(r["entry"]):
                r["path"] = "emb"
    # Exact ties break toward the more recently decided entry (SIMP-D2-093;
    # MemPalace's authored_at tie-break): fresher fact wins on equal evidence.
    rows.sort(key=lambda r: (r["path"] != "none", r["score"], r["entry"].get("importance", 0), r["cov"],
                             _decided_at(r["entry"])),
              reverse=True)
    for r in [r for r in rows if r["path"] != "none"][:cfg.max_entries]:
        r["admitted"] = True
    return {"rows": rows, "signal": q, "dropped": dropped, "noise": noise, "embed": embed_state}


def rank(prompt: str, entries: list, embed=None) -> list:
    """Every candidate with its scores and verdict (see analyse), admitted first."""
    return analyse(prompt, entries, embed)["rows"]


def select(prompt: str, entries: list, embed=None) -> list:
    """Up to MAX_ENTRIES (entry, score) tuples — the hook's view of rank()."""
    return [(r["entry"], r["score"]) for r in rank(prompt, entries, embed) if r["admitted"]]


def _tree():
    """memory_tree, imported on use: it imports this module at its top."""
    try:
        from . import memory_tree
    except ImportError:
        import memory_tree
    return memory_tree


def _tickets_in_tags(tags) -> list:
    """The ticket ids among a memory's tags (a JSON list), in tag order."""
    try:
        values = json.loads(tags) if tags else []
    except (ValueError, TypeError):
        values = re.split(r"[,\s]+", tags or "")
    if not isinstance(values, list):
        return []
    pattern = _tree().TICKET_ID
    return [v.strip() for v in values if isinstance(v, str) and pattern.match(v.strip())]


def decide(prompt: str, pool: list, terms=None, scope: str = None, embed=None, cfg=None, named=None) -> dict:
    """The recall decision over `pool` (SIMP-L3-033, memory #221, R18): the
    hook, explain and --eval all decide here.

    1. Sorted tier: pool memories linked under a node of the walked scopes that
       is neither a root nor an unsorted node, scored by memory_tree.walk with
       the situation `terms` (default: the prompt alone); admitted at
       memory_tree.SHOW_FLOOR.
    2. Unsorted tier: the rest (under an unsorted node, or under none: unfiled),
       scored by analyse() over the WHOLE pool, the population its floors were
       calibrated on (R25: scored alone, a small sub-pool made its best entry
       look strong), each score weighted by its scope (analyse's `scope`,
       SIMP-D1-180), and only those rows taken; a row that clears analyse()'s
       floors is admissible. The tier opens only when the best sorted score is
       below memory_tree.UNSORTED_GATE.
    3. Sorted first by score, at most MAX_PER_NODE per node (the node each
       memory was reached by), then unsorted, up to MAX_ENTRIES entries and
       about MAX_CHARS characters (adding stops at the first entry that would
       pass it). Ties: importance, then _decided_at.

    Returns {rows, signal, dropped, noise, embed, lit, situation, best_sorted,
    unsorted_open}; each row is {entry, tier, node, label, match, score,
    strength, text, words, bm25, cov, cos, shared, admitted}, admitted first
    (words: the situation terms a sorted memory's content carries). match is
    'tree', 'unreached' (sorted, no lit node holds it), or analyse()'s path
    ('kw', 'combined', 'emb', 'none'), or 'gated' (the unsorted tier was
    closed). No state, no DB writes.

    `named` are the scopes the user named (memory_tree.named_scopes over the
    prompt and the last turns; None = over the prompt alone): their roots walk
    and their unsorted memories weigh as the current scope's while
    cfg.name_boost is on (SIMP-D1-180).

    Every constant above is read from `cfg` (memory_tree.RecallConfig, None =
    LIVE); its switches unsorted_pool and admit_needs_prompt change steps 2
    and 3: a sorted row admit_needs_prompt refuses stays unadmitted with
    capped 'prompt', as the per-node cap marks 'node'."""
    tree = _tree()
    c = tree.resolve_config(cfg)
    terms = tree.situation(prompt, cfg=c) if terms is None else terms
    scope = _resolve(scope)
    named = tree.named_scopes([prompt]) if named is None else tuple(named)
    noise = pool_noise(pool, c)
    q = signal_tokens(prompt, noise)
    cache = {}

    def vector(text):
        if "v" not in cache:
            cache["v"] = (embed or _prompt_embedding)(text)   # resolved at call time (monkeypatchable)
        return cache["v"]

    walk_vec = vector(prompt) if len(q) >= c.min_embed_tokens else None
    walked = tree.walk(terms, walk_vec, scope, entries=pool, roots=tree.walk_roots(scope, c, named), cfg=c)
    names = walked["names"]

    def row(e, tier, node, **values):
        base = {"entry": e, "tier": tier, "node": node, "label": tree.path_label(node, names),
                "match": "none", "score": 0.0, "strength": 0.0, "node_strength": 0.0, "ramp": 1.0, "text": 0.0,
                "words": [], "bm25": 0.0, "cov": 0.0,
                "cos": 0.0, "shared": [], "admitted": False}
        base.update(values)
        return base

    rows, unsorted_pool = [], []
    for e in pool:
        place = walked["placed"].get(e["id"])
        if not place or place["tier"] != "sorted":
            unsorted_pool.append(e)
            continue
        m = walked["memories"].get(e["id"])
        if m is None:
            rows.append(row(e, "sorted", place["nodes"][0], match="unreached"))
        else:
            rows.append(row(e, "sorted", m["node"], match="tree", score=m["score"],
                            strength=m["strength"], node_strength=m["node_strength"], ramp=m["ramp"],
                            text=m["text"], words=m["words"]))
    best_sorted = max((r["score"] for r in rows), default=0.0)
    unsorted_open = best_sorted < c.unsorted_gate

    flat_admitted = []
    flat_over = unsorted_pool if c.unsorted_pool == "subpool" else pool
    flat = (analyse(prompt, flat_over, embed=vector, cfg=c, scope=scope, named=named)
            if unsorted_open and unsorted_pool else None)
    for e in ([] if flat else unsorted_pool):
        place = walked["placed"].get(e["id"])
        rows.append(row(e, "unsorted", place["nodes"][0] if place else None, match="gated"))
    unsorted_ids = {e["id"] for e in unsorted_pool}
    for r in (flat["rows"] if flat else []):
        if r["entry"]["id"] not in unsorted_ids:
            continue
        place = walked["placed"].get(r["entry"]["id"])
        rows.append(row(r["entry"], "unsorted", place["nodes"][0] if place else None, match=r["path"],
                        score=r["score"], text=r["cov"], bm25=r["bm25"], cov=r["cov"], cos=r["cos"],
                        shared=r["shared"]))
        if r["path"] != "none":
            flat_admitted.append(rows[-1])

    def order(r):
        return (r["score"], r["entry"].get("importance", 0), _decided_at(r["entry"]))

    from_prompt = tree.prompt_terms(terms) if c.admit_needs_prompt else set()

    def has_prompt(r):
        if from_prompt & set(r["words"]):
            return True
        return walk_vec is not None and _entry_cosine(walk_vec, r["entry"]) >= c.min_cosine

    queue = sorted((r for r in rows if r["tier"] == "sorted" and r["score"] >= c.show_floor),
                   key=order, reverse=True) + flat_admitted
    chosen, chars, per_node = [], 0, Counter()
    for r in queue:
        if r["tier"] == "sorted" and c.admit_needs_prompt and not has_prompt(r):
            r["capped"] = "prompt"   # variant V5: reached through the turns or tickets alone
            continue
        if r["tier"] == "sorted" and c.max_per_node is not None and per_node[r["node"]] >= c.max_per_node:
            r["capped"] = "node"   # a large lit node cannot flood a prompt (memory #226)
            continue
        size = len(_render(r["entry"], r["label"])) + (len(ENTRY_SEPARATOR) if chosen else 0)
        if len(chosen) >= c.max_entries or (chosen and chars + size > c.max_chars):
            break
        r["admitted"] = True
        chosen.append(r)
        chars += size
        if r["tier"] == "sorted":
            per_node[r["node"]] += 1
    rest = sorted((r for r in rows if not r["admitted"]), key=order, reverse=True)

    if "v" in cache:
        embed_state = "ran" if cache["v"] is not None else "unavailable"
    elif len(q) < c.min_embed_tokens:
        embed_state = f"skipped(signal={len(q)})"
    else:
        embed_state = flat["embed"] if flat else "skipped"
    return {"rows": chosen + rest, "signal": q, "dropped": sorted(set(content_tokens(prompt)) - set(q)),
            "noise": noise, "embed": embed_state, "lit": walked["lit"], "situation": terms,
            "best_sorted": best_sorted, "unsorted_open": unsorted_open}


def _verdict(r: dict) -> str:
    """One candidate's verdict; it starts with '<id>' (recall_miss.parse_injected). A sorted
    row: s the score, n the memory's strength (its node's, raised by its own words, SIMP-D1-173),
    lit its node's strength as the lit nodes line shows it, t its own-word share and ramp the
    factor its few own words put on the score."""
    if r["tier"] == "sorted":
        return (f"{r['entry']['id']} {r['match']} s={r['score']:.2f} n={r['strength']:.2f} "
                f"lit={r['node_strength']:.2f} t={r['text']:.2f} ramp={r['ramp']:.2f} @{r['node']} tier=sorted")
    return (f"{r['entry']['id']} {r['match']} b={r['bm25']:.2f} cov={r['cov']:.2f} c={r['cos']:.2f} "
            f"@{r['node'] or 'unfiled'} tier=unsorted")


def _best(rows: list) -> dict:
    return max(rows, key=lambda r: (r["score"], r["cov"], r["cos"]))


def _reason(result: dict) -> str:
    """hook_events reason: each admitted entry with its tier, path and scores,
    then the best rejected candidate — so a miss is diagnosable from hooks.db
    alone. The admitted part comes first, before any ' | '."""
    admitted = [r for r in result["rows"] if r["admitted"]]
    rejected = [r for r in result["rows"] if not r["admitted"]]
    tail = f"signal={len(result['signal'])} emb={result['embed']}"
    if admitted:
        parts = ["; ".join(_verdict(r) for r in admitted)]
        if rejected:
            parts.append(f"best-rejected {_verdict(_best(rejected))}")
        return " | ".join(parts + [tail])
    if result["rows"]:
        return f"no-match best={_verdict(_best(result['rows']))} {tail}"
    return f"no-match {tail}"


SITUATION_PROMPT_ONLY = "prompt only"


def replay_turns(prompt: str, session_id: str = None, created_at: str = None,
                 transcript_path: str = None, cfg=None):
    """(turns, source) before a logged prompt (ruling R19): from the
    transcript file when it still exists ('transcript'), else from
    conversation_history.db ('history'); ([], SITUATION_PROMPT_ONLY) without
    a time or when neither has them. Read-only."""
    tree = _tree()
    turns, source = [], SITUATION_PROMPT_ONLY
    if created_at:
        try:
            if transcript_path and Path(str(transcript_path)).expanduser().is_file():
                turns, source = tree.transcript_turns_before(transcript_path, created_at, prompt,
                                                             cfg=cfg), "transcript"
            if not turns:
                turns, source = tree.history_turns_before(session_id, created_at, prompt, cfg=cfg), "history"
        except (OSError, sqlite3.Error):
            turns = []
    return (turns, source) if turns else ([], SITUATION_PROMPT_ONLY)


def replay_situation(prompt: str, session_id: str = None, created_at: str = None,
                     transcript_path: str = None, stored_terms=None, scope: str = 'auto', cfg=None,
                     read=None):
    """(terms, source) of a logged prompt's situation, rebuilt in the order of
    ruling R19: the turns before `created_at` (replay_turns; `read` is their
    (turns, source) when the caller has read them already); else the weighted
    terms the row stored ('stored'); else the prompt alone
    (SITUATION_PROMPT_ONLY). Tickets in play are the ones named in the prompt
    and the turns (the session's touched tickets are live only); each turn and
    ticket gives its most specific terms in `scope`'s tree (R22). Read-only.
    The turn count and the weights come from `cfg` (None = LIVE)."""
    tree = _tree()
    turns, source = read if read is not None else replay_turns(prompt, session_id, created_at,
                                                                transcript_path, cfg)
    if not turns:
        stored = tree.situation_from_terms(stored_terms)
        if stored:
            return stored, "stored"
        source = SITUATION_PROMPT_ONLY
    named = tree.ticket_ids_in(" ".join([prompt, *turns]))
    specificity = tree.term_specificity(_resolve(scope))
    return tree.situation(prompt, turns, tree.ticket_facts(named), specificity, cfg), source


def _resolve(scope: str) -> str:
    return memory_db._session_scope(scope)


def _live_turns(prompt: str, transcript_path, cfg=None) -> list:
    """The last turns from the transcript's tail; [] on any failure."""
    try:
        return _tree().live_turns(transcript_path, prompt, cfg=cfg)
    except Exception:
        return []


def live_situation(prompt: str, transcript_path, session_id: str, scope: str = 'auto', cfg=None,
                   turns=None) -> list:
    """The hook's situation: the last turns from the transcript's tail (or
    `turns`, already read by the caller), the tickets named in the prompt and
    those turns, plus up to SESSION_TICKETS tickets touched this session. Each
    part fails open to nothing. The hook passes no `cfg`: it runs LIVE."""
    tree = _tree()
    if turns is None:
        turns = _live_turns(prompt, transcript_path, cfg)
    ids = tree.ticket_ids_in(" ".join([prompt, *turns]))
    try:
        ids += [t for t in _session_tickets(session_id) if t not in ids]
        tickets = tree.ticket_facts(ids)
    except Exception:
        tickets = []
    try:
        specificity = tree.term_specificity(_resolve(scope))
    except Exception:
        specificity = {}
    return tree.situation(prompt, turns, tickets, specificity, cfg)


def _session_tickets(session_id: str) -> list:
    """Up to SESSION_TICKETS tickets touched this session, newest first: the
    ticket gate's own check from its session_start stamp; none without one."""
    state = hook_state.get_state("ticket_gate", session_id) or {}
    start = state.get("session_start") if isinstance(state, dict) else None
    if not start:
        return []
    try:
        from ..tickets import pretooluse_gate
    except ImportError:
        from tickets import pretooluse_gate
    return list(pretooluse_gate._has_session_ticket(start))[:_tree().SESSION_TICKETS]


def replay(prompt: str, session_id: str = None, created_at: str = None, scope: str = 'auto',
           transcript_path: str = None, stored_terms=None, cfg=None) -> dict:
    """The recall decision for one prompt against the hook's pool for `scope`
    with nothing excluded, minus every entry created after `created_at` (it did
    not exist when the prompt was made): decide()'s result plus
    situation_source. The situation is rebuilt by replay_situation; with no
    session or time it is the prompt alone. Read-only. explain (current
    branch, no time) and --eval both decide through here, under `cfg` (None =
    LIVE). The pool covers every scope, as the hook's does (SIMP-D1-180)."""
    pool = candidates(set(), POOL_SCOPE)
    if created_at:
        pool = [e for e in pool if str(e.get("created_at") or "") <= created_at]
    read = replay_turns(prompt, session_id, created_at, transcript_path, cfg)
    terms, source = replay_situation(prompt, session_id, created_at, transcript_path, stored_terms, scope, cfg,
                                     read=read)
    result = decide(prompt, pool, terms, scope, cfg=cfg, named=_tree().named_scopes([prompt, *read[0]]))
    result["situation_source"] = source
    return result


def _lit_line(lit: list, limit: int = 10) -> str:
    return ", ".join(f"{n['path']} {n['strength']:.2f} (own {n['own']:.2f})" for n in lit[:limit]) or "(none)"


def explain(prompt: str, cfg=None) -> int:
    """`--explain "<prompt>"`: replay the hook's decision for a prompt against the
    current pool and print every verdict. Read-only — no hooks.db row, no
    access bookkeeping, no session throttle. The CLI passes no `cfg` (LIVE)."""
    pool = candidates(set(), POOL_SCOPE)
    result = replay(prompt, cfg=cfg)
    rows = result["rows"]
    embedded = sum(1 for e in pool if e.get("embedding"))
    noise = sorted(result["noise"])
    c = _tree().resolve_config(cfg)
    print(f"pool: {len(pool)} candidates ({embedded} with embeddings); "
          f"pool-noise tokens: {len(noise)}" + (f" ({', '.join(noise[:12])}{', ...' if len(noise) > 12 else ''})" if noise else ""))
    print(f"prompt: {prompt}")
    terms = result["situation"]
    print(f"[situation: {result['situation_source']}] {len(terms)} term(s): "
          + (", ".join(f"{t[0]} {t[1]:g}" for t in terms[:12]) + (", ..." if len(terms) > 12 else "") or "-"))
    print(f"signal tokens: {', '.join(result['signal']) or '(none)'}")
    print(f"dropped (noise/digits/short): {', '.join(result['dropped']) or '-'}")
    print(f"emb={result['embed']}  floors: hits>={c.min_hits} cov>={c.min_coverage} cos>={c.min_cosine} "
          f"bm25>={c.min_bm25} combined>={c.min_combined} show>={c.show_floor}")
    print(f"lit nodes: {_lit_line(result['lit'])}")
    state = "open" if result["unsorted_open"] else "closed"
    print(f"unsorted tier: {state} (best sorted {result['best_sorted']:.2f}, "
          f"UNSORTED_GATE {c.unsorted_gate})")
    admitted = [r for r in rows if r["admitted"]]
    print("ADMITTED:")
    for r in admitted:
        print(f"  {_verdict(r)}  path: {r['label']}  shared: {', '.join(r['shared']) or '-'}")
    if not admitted:
        print("  (none)")
    rejected = [r for r in rows if not r["admitted"]]
    print("REJECTED (top 3):")
    for r in rejected[:3]:
        print(f"  {_verdict(r)}  path: {r['label']}  shared: {', '.join(r['shared']) or '-'}")
    if not rejected:
        print("  (none)")
    return 0


def _one_line(text: str, width: int) -> str:
    return " ".join((text or "").split())[:width]


class HooksDbError(Exception):
    """A hooks.db read failed (locked, unreadable, not a database): kept apart
    from memory.db errors so --eval names the file that failed."""


def _hooks_db_rows(sql: str, params=()) -> list:
    """Rows from hooks.db opened read-only; [] when the file or the table is
    missing (a checkout whose hooks predate recall_log). Any other sqlite error
    (locked, unreadable, not a database) is raised as HooksDbError: it is not
    "no cases"."""
    db = Path(hook_state.DB_PATH)
    if not db.exists():
        return []
    try:
        con = connect_db(f"file:{db.as_posix()}?mode=ro", uri=True)
        try:
            con.row_factory = sqlite3.Row
            return [dict(r) for r in con.execute(sql, params).fetchall()]
        finally:
            con.close()
    except sqlite3.OperationalError as e:
        if str(e).startswith("no such table"):
            return []
        raise HooksDbError(f"{type(e).__name__}: {e}") from e
    except sqlite3.Error as e:
        raise HooksDbError(f"{type(e).__name__}: {e}") from e


def _not_candidate_reason(entry_id: str, scope: str = POOL_SCOPE, created_at: str = None) -> str:
    """Why an entry is not in candidates(set(), scope) as replay() filtered it,
    in the terms of its filters (replay's pool is POOL_SCOPE: every scope)."""
    pred_sql, pred_params = memory_db.scope_predicate(scope)
    row = None
    for _, con in _each_file():          # the store that holds it
        con.row_factory = sqlite3.Row
        found = con.execute("SELECT * FROM memory_entries WHERE id = ?", (entry_id,)).fetchone()
        if found is None:
            continue
        row = dict(found)
        visible = con.execute(f"SELECT 1 FROM memory_entries WHERE {pred_sql} AND id = ?",
                              [*pred_params, entry_id]).fetchone()
        expired = con.execute("SELECT 1 FROM memory_entries WHERE id = ? AND expires_at IS NOT NULL "
                              "AND expires_at <= datetime('now')", (entry_id,)).fetchone()
        break
    if row is None:
        return "not in memory.db"
    if not row.get("is_active"):
        return "inactive"
    if expired:
        return "expired"
    if not visible:
        shown = memory_db._default_scope() if scope == 'auto' else scope
        return f"scope {row.get('scope')} not visible in scope {shown}"
    if (row.get("importance") or 0) < MIN_IMPORTANCE:
        return f"importance {row.get('importance')} below MIN_IMPORTANCE {MIN_IMPORTANCE}"
    if created_at and str(row.get("created_at") or "") > created_at:
        return f"created {row.get('created_at')}, after the prompt"
    if row.get("type") == "event":
        return f"event older than EVENT_MAX_AGE_DAYS ({EVENT_MAX_AGE_DAYS} days)"
    return "excluded from the pool"


EVAL_NOISE_ROWS = 50   # newest recall_log rows no miss points at, replayed as a noise sample
EVAL_NOISE_SHOWN = 5   # new-admit lines printed
UNSCOPED_NOTE = "  [scope not recorded: replayed against the current pool]"


def _row_scope(session_id: str, created_at: str, recorded: str):
    """(scope, note) a recall_log row is replayed under: the scope it recorded;
    else the project its session's branch maps to, from the conversation
    message nearest the row; else the current pool, with a note saying so."""
    if recorded:
        return recorded, ""
    try:
        try:
            from . import recall_miss
        except ImportError:
            import recall_miss
        derived = recall_miss.session_scope_at(session_id, created_at)
    except Exception:
        derived = None
    return (derived, "") if derived else ('auto', UNSCOPED_NOTE)


def evaluate(cfg=None) -> int:
    """`--explain --eval`: replay every logged recall miss (SIMP-L3-030) and say
    whether recall would show the memory now, then replay a sample of recent
    prompts to count what recall would admit that it did not then (new
    admits) and what it injected then that it would not now (lost admits). Each row is
    replayed under the scope it was decided in, against the entries that existed
    then. Read-only: hooks.db and conversation_history.db are opened read-only,
    no access bookkeeping. The CLI passes no `cfg` (LIVE)."""
    try:
        return _evaluate(cfg)
    except HooksDbError as e:
        print(f"ERROR hooks.db could not be read: {e}")
        return 1
    except sqlite3.Error as e:   # every other read here is memory.db's (the pool, the entry rows)
        print(f"ERROR memory.db could not be read: {type(e).__name__}: {e}")
        return 1


def _json_value(text):
    try:
        return json.loads(text) if text else None
    except ValueError:
        return None


def _replay_row(row: dict, scope: str, cfg=None) -> dict:
    """replay() for a recall_log row (or a miss joined to one)."""
    return replay(row["prompt_excerpt"] or "", row["session_id"], row["created_at"], scope=scope,
                  transcript_path=row.get("transcript_path"),
                  stored_terms=_json_value(row.get("situation_terms")), cfg=cfg)


def _situation_note(result: dict) -> str:
    return f"  [situation: {SITUATION_PROMPT_ONLY}]" if result["situation_source"] == SITUATION_PROMPT_ONLY else ""


def _miss_why(result: dict, pos: int, cfg=None) -> str:
    """Why the replay did not admit rows[pos], in the terms of the tiers."""
    c = _tree().resolve_config(cfg)
    r = result["rows"][pos]
    why = f"{r['tier']}, {r['label']}; rank {pos + 1}, {_verdict(r)}"
    if r["match"] == "unreached":
        why += "; no lit node holds it"
    elif r["match"] == "gated":
        why += f"; unsorted tier closed: best sorted {result['best_sorted']:.2f} >= UNSORTED_GATE {c.unsorted_gate}"
    elif r["tier"] == "sorted" and r["score"] < c.show_floor:
        why += f"; below SHOW_FLOOR {c.show_floor}"
    elif r.get("capped") == "prompt":
        why += "; no prompt word or meaning in its match (admit_needs_prompt)"
    elif r.get("capped") == "node":
        why += f"; cut by MAX_PER_NODE {c.max_per_node} at {r['node']}"
    elif r["tier"] == "sorted" or r["match"] != "none":
        why += f"; cut by MAX_ENTRIES {c.max_entries} / MAX_CHARS {c.max_chars}"
    return why


def _evaluate(cfg=None) -> int:
    # Read-only never migrates: a hooks.db no hook has opened since the scope
    # column shipped lacks it, and its rows read as unscoped.
    has_scope = "scope" in {r["name"] for r in _hooks_db_rows("PRAGMA table_info(recall_log)")}
    scope_col = "scope" if has_scope else "NULL AS scope"
    misses = _hooks_db_rows(
        "SELECT m.id, m.entry_id, m.session_id, m.recall_log_id, l.prompt_excerpt, l.created_at, "
        f"l.transcript_path, l.situation_terms, {'l.scope' if has_scope else 'NULL AS scope'} "
        "FROM recall_misses m LEFT JOIN recall_log l ON l.id = m.recall_log_id ORDER BY m.id")
    noise_rows = _hooks_db_rows(
        f"SELECT id, session_id, prompt_excerpt, transcript_path, situation_terms, injected, created_at, "
        f"{scope_col} FROM recall_log "
        "WHERE id NOT IN (SELECT recall_log_id FROM recall_misses WHERE recall_log_id IS NOT NULL) "
        "ORDER BY created_at DESC, id DESC LIMIT ?", (EVAL_NOISE_ROWS,))
    # A miss logged before v7 names its memory by the old integer id.
    stored = _stored_ids([m["entry_id"] for m in misses])
    for m in misses:
        m["entry_id"] = stored[m["entry_id"]]
    lines, hit, miss, skipped = [], 0, 0, 0
    for m in misses:
        if m["created_at"] is None:   # no recall_log row behind the miss
            skipped += 1
            lines.append(f"  SKIP  memory {m['entry_id']}  (no prompt recorded)")
            continue
        scope, note = _row_scope(m["session_id"], m["created_at"], m["scope"])
        result = _replay_row(m, scope, cfg)
        note = _situation_note(result) + note
        where = (f"memory {m['entry_id']}  prompt {m['recall_log_id']}  session {(m['session_id'] or '')[:8]}  "
                 f"{m['created_at']}  \"{_one_line(m['prompt_excerpt'], 60)}\"")
        rows = result["rows"]
        pos = next((i for i, r in enumerate(rows) if r["entry"]["id"] == m["entry_id"]), None)
        if pos is not None and rows[pos]["admitted"]:
            hit += 1
            lines.append(f"  HIT   {where}  ({rows[pos]['tier']}, {rows[pos]['label']}){note}")
            continue
        miss += 1
        if pos is None:
            why = f"not a candidate: {_not_candidate_reason(m['entry_id'], created_at=m['created_at'])}"
        else:
            why = _miss_why(result, pos, cfg)
        lines.append(f"  MISS  {where}  ({why}){note}")
    if misses:
        print(f"MISSES: {len(misses)} case(s) — {hit} hit, {miss} miss, {skipped} skipped")
    else:
        print("MISSES: 0 case(s)")
    for line in lines:
        print(line)

    # What each sampled row's session had already injected before it: the
    # once-per-session throttle held those back, so admitting them now is not new.
    sessions = sorted({r["session_id"] for r in noise_rows if r["session_id"] is not None})
    history = _hooks_db_rows(
        f"SELECT id, session_id, injected, created_at FROM recall_log WHERE session_id IN "
        f"({','.join('?' * len(sessions))})", sessions) if sessions else []

    def _raw(text):
        value = _json_value(text)
        return value if isinstance(value, list) else []

    # A row logged before v7 lists the old integer ids it injected.
    stored = _stored_ids([eid for r in noise_rows + history for eid in _raw(r["injected"])])

    def _ids(text):
        return {stored[eid] for eid in _raw(text)}

    admitted_now = logged_then = 0
    new_admits, lost_admits = [], []
    # Ruling R26: replayed in prompt order, so a memory the replay admitted on an
    # earlier prompt of the session is not new (or lost) again on a later one.
    replayed_before = {}
    for row in sorted(noise_rows, key=lambda r: (r["created_at"], r["id"])):
        logged = _ids(row["injected"])
        logged_order = list(dict.fromkeys(stored[eid] for eid in _raw(row["injected"])))   # as logged
        shown_before = set()
        for h in history:
            if h["session_id"] == row["session_id"] and \
                    (h["created_at"], h["id"]) < (row["created_at"], row["id"]):
                shown_before |= _ids(h["injected"])
        earlier = replayed_before.setdefault(row["session_id"], set())
        scope, note = _row_scope(row["session_id"], row["created_at"], row["scope"])
        result = _replay_row(row, scope, cfg)
        note = _situation_note(result) + note
        now = [r["entry"]["id"] for r in result["rows"] if r["admitted"]]
        admitted_now += len(now)
        logged_then += len(logged)
        new_admits += [(eid, row, note) for eid in now
                       if eid not in logged and eid not in shown_before and eid not in earlier]
        # Ruling R18: what the old recall injected that this one would not, for the user's review.
        lost_admits += [(eid, row, note) for eid in logged_order
                        if eid not in now and eid not in shown_before and eid not in earlier]
        earlier |= set(now)
    newest_first = {row["id"]: i for i, row in enumerate(noise_rows)}
    new_admits.sort(key=lambda a: newest_first[a[1]["id"]])
    lost_admits.sort(key=lambda a: newest_first[a[1]["id"]])
    if noise_rows:
        print(f"NOISE: {len(noise_rows)} recent prompt(s) replayed — {admitted_now} admitted now, "
              f"{logged_then} logged then, {len(new_admits)} new admit(s), {len(lost_admits)} lost admit(s)")
    else:
        print("NOISE: 0 recent prompt(s) replayed")
    for eid, row, note in new_admits[:EVAL_NOISE_SHOWN]:
        print(f"  +{eid} at prompt {row['id']}: \"{_one_line(row['prompt_excerpt'], 60)}\"{note}")
    for eid, row, note in lost_admits[:EVAL_NOISE_SHOWN]:
        print(f"  -{eid} at prompt {row['id']}: \"{_one_line(row['prompt_excerpt'], 60)}\"{note}")
    return 0


def _decided_at(entry: dict) -> str:
    """authored_at when present, else created_at (SIMP-D2-093)."""
    return str(entry.get("authored_at") or entry.get("created_at") or "")


# The context marker supersede_entry writes: 'supersedes <TEXT-ID>' since v7,
# 'supersedes #<old id>' in a row written before it.
_SUPERSEDES = re.compile(r"supersedes (?:#(\d+)|([A-Z0-9]+-M-[A-Z0-9]+-\d+))")


def _stored_ids(values) -> dict:
    """{value: the stored text id} for ids read from stored history: hooks.db
    rows and session state written before v7 hold old integer ids or their
    string form, resolved through memory_db's old_id. A text id is already
    the stored form; a value that does not resolve, or a memory.db that
    cannot be read, maps to itself. Read-only, one connection."""
    out = {v: v for v in values}
    old = [v for v in out if not (isinstance(v, str) and "-M-" in v.upper())]
    if not old:
        return out
    try:
        # Each store once; this computer's row wins (an old number counted here), else the first that holds
        # it (ruling memory #703: a commit_db store also holds the other computer's numbers).
        for _, con in _each_file():
            for v in old:
                if out[v] == v or not memory_db.from_this_computer(out[v]):
                    found = memory_db._resolve_on(con, v)
                    if found is not None and (out[v] == v or memory_db.from_this_computer(found)):
                        out[v] = found
    except sqlite3.Error:
        pass
    return out


def _superseded_ids(context: str) -> list:
    """The ids a context's supersedes markers name, as stored text ids; an old
    '#N' that no longer resolves stays '#N'."""
    found = _SUPERSEDES.findall(context or "")
    stored = _stored_ids([int(old) for old, _ in found if old])
    out = []
    for old, text in found:
        if not text:
            text = stored[int(old)] if isinstance(stored[int(old)], str) else f"#{old}"
        out.append(text)
    return out


ENTRY_SEPARATOR = "\n\n---\n\n"


def _render(entry: dict, label: str = "unfiled") -> str:
    """Head line, then 'path: <tree path>  (<ticket ids from its tags>)', then
    the content (SIMP-L3-033)."""
    content = (entry.get("content") or "").strip()
    if len(content) > ENTRY_CHARS:
        content = content[:ENTRY_CHARS - 3] + "..."
    head = (f"{entry['id']} [{entry.get('type')}, importance {entry.get('importance')}, "
            f"scope {entry.get('scope')}, recorded {_decided_at(entry)[:10]}]")
    olds = _superseded_ids(entry.get("context"))
    if olds:  # the older rule is retired — say so, or a stale memory of it may win
        head += " (supersedes " + ", ".join(olds) + " — the earlier entry is retired)"
    tickets = _tickets_in_tags(entry.get("tags"))
    path = f"path: {label}" + (f"  ({', '.join(tickets)})" if tickets else "")
    return f"{head}\n{path}\n{content}"


def _marker(chosen: list) -> str:
    """'[memory-recall: SIMP-M-D1-530 memory tree, SIMP-M-D1-088 unfiled]': each id with the last
    segment of the label its injected path line shows, a topic over
    MARKER_TOPIC_CHARS cut with '…' (SIMP-D1-175)."""
    parts = []
    for r in chosen:
        topic = r["label"].rsplit(" > ", 1)[-1]
        if len(topic) > MARKER_TOPIC_CHARS:
            topic = topic[:MARKER_TOPIC_CHARS - 1] + "…"
        parts.append(f"{r['entry']['id']} {topic}")
    return "[memory-recall: " + ", ".join(parts) + "]"


def _held_in(path, entry_id) -> bool:
    """True when the store at `path` holds `entry_id`; read-only, False on any error."""
    try:
        con = connect_db(f"file:{Path(path).as_posix()}?mode=ro", uri=True)
        try:
            return con.execute("SELECT 1 FROM memory_entries WHERE id = ?", (entry_id,)).fetchone() is not None
        finally:
            con.close()
    except sqlite3.Error:
        return False


def _touch(ids: list, session_id: str = None) -> None:
    """Access bookkeeping — the only memory.db write this hook makes, in the
    store that holds each memory (SIMP-D1-180), except another commit_db
    project's store (memory_db.quiet_store), which is left as it was. Fail-open,
    and never creates a file: a store that is not there is not written (nor is
    the combined file once it is gone). access_type is CHECK-constrained to
    read/search/update/reference; an unprompted injection is a 'reference'."""
    left = [eid for eid in dict.fromkeys(ids)]
    if not left:
        return
    first = []                   # the stores the ids' prefixes name, opened first
    for eid in left:
        try:
            scope = memory_db._scope_of_prefix(str(eid).split("-", 1)[0]) if "-M-" in str(eid).upper() else None
            path = memory_db.store_path(scope) if scope else None
        except Exception:
            path = None
        if path is not None and path not in first:
            first.append(path)
    for path in first + [p for p in _files() if p not in first]:
        if not left:
            break
        try:
            if not Path(path).is_file():
                continue
            if memory_db.quiet_store(path):
                # Another commit_db project's store is tracked by its git repository: a memory shown from it
                # leaves the file as it was (review minor 5, SIMP-D1-180).
                left = [eid for eid in left if not _held_in(path, eid)]
                continue
            con = connect_db(f"file:{Path(path).as_posix()}?mode=rw", uri=True)
            try:
                con.execute("PRAGMA busy_timeout=2000")
                done = []
                for eid in left:
                    cur = con.execute("UPDATE memory_entries SET last_accessed = CURRENT_TIMESTAMP, "
                                      "access_count = access_count + 1 WHERE id = ?", (eid,))
                    if cur.rowcount:
                        con.execute("INSERT INTO memory_access_log (memory_id, access_type, session_id) "
                                    "VALUES (?, ?, ?)", (eid, "reference", session_id))
                        done.append(eid)
                con.commit()
            finally:
                con.close()
            left = [eid for eid in left if eid not in done]
        except Exception:
            continue


USAGE = (
    'usage: memory_recall.py --explain "<prompt>"   (simplex memory explain "<prompt>")\n'
    "       replays the recall decision for a prompt read-only: signal tokens, then every\n"
    "       candidate ADMITTED/REJECTED with its scores. Without --explain the script is\n"
    "       the UserPromptSubmit hook and reads the hook payload from stdin.\n"
    "       memory_recall.py --explain --eval   (simplex memory explain --eval)\n"
    "       replays every logged recall miss read-only: HIT when recall would show the\n"
    "       memory now, MISS with its rank or why it is not a candidate, then a noise\n"
    "       sample of recent prompts with what recall would admit now that it did not then\n"
    "       (new admits) and what it injected then that it would not now (lost admits)."
)


def sanitize_session_id(raw) -> str:
    """The hook's session key: hooks.db rows are keyed by this form."""
    return re.sub(r"[^A-Za-z0-9_-]", "_", str(raw))[:64]


def _format_audit_terms(terms: list, limit: int = 15) -> str:
    """Format situation_terms for <memory-audit> diagnostics."""
    if not terms:
        return "(none)"
    parts = []
    for t in terms[:limit]:
        if isinstance(t, (tuple, list)):
            if len(t) >= 3:
                w = f"{t[1]:g}" if isinstance(t[1], (int, float)) else str(t[1])
                parts.append(f"{t[0]} {w} [{t[2]}]")
            elif len(t) == 2:
                w = f"{t[1]:g}" if isinstance(t[1], (int, float)) else str(t[1])
                parts.append(f"{t[0]} {w}")
            elif len(t) == 1:
                parts.append(str(t[0]))
        else:
            parts.append(str(t))
    if not parts:
        return "(none)"
    return ", ".join(parts) + (", ..." if len(terms) > limit else "")


def format_audit_block(chosen: list, result: dict, scope: str, recall_log_id=None,
                       reviewed_ids=None, tally=None) -> str:
    """Build the <memory-audit> diagnostic & proposal-table context block for
    turns where Memory Audit is ON and at least one memory was recalled (SIMP-D2-285)."""
    reviewed_set = {str(x) for x in (reviewed_ids or ())}
    legacy_reviewed = memory_audit._legacy_reviewed_ids(reviewed_set)

    log_label = f"#{recall_log_id}" if recall_log_id is not None else "unavailable"
    cite_label = f"recall_log #{recall_log_id}" if recall_log_id is not None else "recall_log #<id>"
    best_sorted = float(result.get("best_sorted") or 0.0)
    unsorted_state = "open" if result.get("unsorted_open") else "closed"
    terms_line = _format_audit_terms(result.get("situation") or [], limit=15)
    lit_line = _lit_line(result.get("lit") or [], limit=8)

    lines = [
        "<memory-audit> Memory Audit is ON for this session. Append a weekly-sweep-style "
        "proposal table at the end of your reply for the recalled memories below. Primary "
        "goal: diagnose memory-architecture flaws from the recall_log trace below (not only "
        "entry-level bandaids).",
        f"recall_log_id: {log_label} | scope: {scope} | embed: {result.get('embed', '?')} | "
        f"unsorted_tier: {unsorted_state} (best_sorted={best_sorted:.2f})",
        f"situation_terms: {terms_line}",
        f"lit_nodes: {lit_line}",
        "recalled:",
    ]

    for r in chosen:
        entry = r["entry"]
        eid = str(entry["id"])
        old_id = entry.get("old_id")
        is_rev = (
            eid in reviewed_set
            or (old_id is not None and str(old_id) in reviewed_set)
            or memory_audit._is_entry_reviewed(eid, old_id, reviewed_set, legacy_reviewed)
        )
        rev_str = "yes" if is_rev else "no"
        group = r.get("node") or "unfiled"
        prefix = (
            f"- {eid} | scope={entry.get('scope')} | group={group} | "
            f"imp={entry.get('importance')} | type={entry.get('type')} | reviewed={rev_str}"
        )
        if r.get("tier") == "sorted":
            words = ", ".join(str(w) for w in (r.get("words") or [])[:10]) or "-"
            score = float(r.get("score") or 0.0)
            strength = float(r.get("strength") or 0.0)
            node_strength = float(r.get("node_strength") or 0.0)
            text_score = float(r.get("text") or 0.0)
            ramp = float(r.get("ramp") if r.get("ramp") is not None else 1.0)
            lines.append(
                f"{prefix} | tier=sorted match={r.get('match')} score={score:.2f} "
                f"strength={strength:.2f} node_strength={node_strength:.2f} "
                f"text={text_score:.2f} ramp={ramp:.2f} words={words}"
            )
        else:
            shared = ", ".join(str(w) for w in (r.get("shared") or [])[:10]) or "-"
            score = float(r.get("score") or 0.0)
            bm25 = float(r.get("bm25") or 0.0)
            cov = float(r.get("cov") or 0.0)
            cos = float(r.get("cos") or 0.0)
            lines.append(
                f"{prefix} | tier=unsorted match={r.get('match')} score={score:.2f} "
                f"bm25={bm25:.2f} cov={cov:.2f} cos={cos:.2f} shared={shared}"
            )

    lines.extend([
        f"tally: {memory_audit.format_footer_line(tally)}",
        "Proposal table columns: | id | group | imp | fit | summary | rec | why | "
        "(fit: good/weak/noise; summary: <=12 words from full entry; "
        "rec: keep, retire, move -> <group>, imp <N>, or arch-bug; why: <=8 words).",
        "Architecture-flaw categories to watch: over-broad node keywords, generic situation_terms, "
        "unsorted catch-all, importance override, cross-scope bleed, write-time bugs.",
        'Entry actions + mark reviewed: `simplex memory retire <ID> --reason "..."`, '
        "`simplex memory tree link/unlink <ID> <group>`, `simplex memory set-importance <ID> <1-10>`, "
        "`simplex memory audit review <ID...> --action <keep|retire|move|set-importance|miss|ticket>`.",
        "Miss check: search for what should have surfaced + `simplex memory miss <ID>`.",
        f"Architecture bug: `simplex ticket create --type bug --origin agent_found ...` citing {cite_label}.",
        "Backlog drain on demand: `simplex memory audit next 10 --json`.",
        "</memory-audit>",
    ])
    return "\n".join(lines)


def _log_decision(session_id: str, prompt: str, transcript_path, result: dict, ids: list,
                  scope: str = None):
    """One recall_log row per decision (SIMP-L3-030): the weighted situation
    terms and the brightest lit nodes since SIMP-L3-033. Fail-open: returns
    the new row id or None, never changing the hook's output."""
    try:
        lit = [[n["path"], n["strength"]] for n in result["lit"]]
        return hook_state.log_recall(session_id, prompt, transcript_path, result["situation"], ids, scope,
                                     lit_nodes=lit)
    except Exception:
        return None


def short_or_command(prompt: str) -> bool:
    """True for a prompt the hook skips before any decision: empty, a slash
    command, or under MIN_PROMPT_WORDS words (logged short-or-command-prompt)."""
    return not prompt or prompt.startswith("/") or len(prompt.split()) < MIN_PROMPT_WORDS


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
        if words == ["--eval"]:
            return evaluate()
        return explain(" ".join(words))
    t0 = time.time()
    data = json.loads(sys.stdin.buffer.read().decode("utf-8-sig"))
    prompt = (data.get("user_input") or data.get("prompt") or "").strip()
    session_id = sanitize_session_id(data.get("session_id", "unknown"))
    project_resolver.use_session(session_id)   # resolve through this session's stamp (SIMP-D1-121)

    def _done(outcome: str, reason: str = "") -> int:
        hook_state.log_event("memory_recall", session_id, "invocation", outcome,
                             reason=reason, duration_ms=int((time.time() - t0) * 1000))
        return 0

    parsed_toggle = memory_audit.parse_toggle_command(prompt)
    effective_prompt = parsed_toggle[1] if parsed_toggle is not None else prompt

    if short_or_command(effective_prompt):
        return _done("skipped", "short-or-command-prompt")
    if hook_state.is_task_notification(effective_prompt):
        # A finished subagent's report, not the user's words (SIMP-D2-020).
        return _done("skipped", "task-notification")
    if hook_state.is_harness_prompt(effective_prompt):
        return _done("skipped", "harness-prompt")

    state = hook_state.get_state("memory_recall", session_id, default={}) or {}
    injected = list(state.get("injected", []))

    try:
        stored = _stored_ids(injected)   # a session begun before v7 holds old ids
        injected = list(dict.fromkeys(stored[i] for i in injected))
        scope = memory_db._default_scope()   # what 'auto' resolves to, recorded with the decision
        pool = candidates(set(injected), POOL_SCOPE)
        turns = _live_turns(prompt, data.get("transcript_path"))
        terms = live_situation(effective_prompt, data.get("transcript_path"), session_id, scope, turns=turns)
        result = decide(effective_prompt, pool, terms, scope, named=_tree().named_scopes([effective_prompt, *turns]))
        chosen = [r for r in result["rows"] if r["admitted"]]
    except Exception as e:
        if not state.get("degraded_reported"):
            state["degraded_reported"] = True
            hook_state.set_state("memory_recall", session_id, state)
            print(json.dumps({"systemMessage":
                              f"[memory-recall degraded: {type(e).__name__}: {e} — run doctor.py]"}))
        return _done("degraded", type(e).__name__)

    ids = [r["entry"]["id"] for r in chosen]
    recall_log_id = _log_decision(session_id, effective_prompt, data.get("transcript_path"), result, ids, scope)
    if not chosen:
        return _done("skipped", _reason(result))

    audit_on = parsed_toggle[0] if parsed_toggle is not None else hook_state.is_memory_audit_on(session_id)
    if audit_on:
        reviewed_ids = hook_state.reviewed_entry_ids()
        try:
            tally = memory_audit.unreviewed_tally(scope)
        except Exception:
            tally = None
        context = (
            PREAMBLE_AUDIT
            + ENTRY_SEPARATOR.join(_render(r["entry"], r["label"]) for r in chosen)
            + "\n</memory-recall>\n\n"
            + format_audit_block(
                chosen,
                result,
                scope,
                recall_log_id=recall_log_id,
                reviewed_ids=reviewed_ids,
                tally=tally,
            )
        )
    else:
        context = PREAMBLE + ENTRY_SEPARATOR.join(_render(r["entry"], r["label"]) for r in chosen) + "\n</memory-recall>"
    print(json.dumps({
        "systemMessage": _marker(chosen),
        "hookSpecificOutput": {
            "hookEventName": "UserPromptSubmit",
            "additionalContext": context,
        },
    }))
    state["injected"] = list(dict.fromkeys(injected + ids))   # in the order shown
    hook_state.set_state("memory_recall", session_id, state)
    _touch(ids, session_id)
    return _done("fired", _reason(result))


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        sys.exit(0)  # fail-open, always
