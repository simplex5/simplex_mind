"""
Tool: Subconscious Miss Audit (weekly scheduled run + in-session review CLI)
Purpose: Measure whether the subconscious recall hook fires at the right
         moments, and propose trigger changes from real evidence (SIMP-D2-130).
         Replaces subconscious_autotune.py, whose embedding-similarity gate
         learned what the user works on (topics) instead of what kind of moment
         a prompt is — its approved phrases ("claude code", "bug tickets")
         caused 4 of 13 real fires in a measured week, none of which fit.

How it works:
1. Load the user's real prompts from conversation_history.db — the same
   eligibility the hook applies (no slash commands, no short confirmations,
   no background-task notifications) plus transcript artifacts filtered out.
2. LABEL each not-yet-labelled prompt with a headless `claude -p` call
   (distiller.call_claude, batches of BATCH_SIZE): one of
   correction | bug_report | review_request | none, plus the shortest phrase in
   the prompt that signals the moment. Labels are cached in the state file by
   message uuid, so every prompt is paid for once.
3. EVALUATE the current index with the hook's own matcher: per moment, recall
   (labelled prompts a piece of that moment fired on) and precision (fires that
   landed on the right moment); the misses and false fires behind them.
   Trigger quality only — cooldown and MAX_PIECES delivery limits are ignored.
4. PROPOSE: "add" the signal phrases of missed prompts (support >= 2 prompts
   across >= 2 sessions, label-based precision >= 0.6 over every labelled
   prompt containing the phrase), and "remove" keywords whose fires mostly
   land on other moments. Queued for the user, never applied automatically.

Unattended spend (a deliberate, documented exception to the distiller's
never-unattended rule, user decision 2026-09-27): the weekly run makes at most
MAX_CALLS_PER_RUN model calls; anything beyond carries to the next run.

Approvals write the gitignored personal overlay
(database/memory/subconscious_keywords.json) — additions as "phrase",
removals of a committed default as "-phrase" — and rebuild the index.

State (gitignored): database/memory/subconscious_audit_state.json
    {labels: {uuid: {moment, signal, session, ts}}, last_run, last_run_summary,
     last_run_error, metrics, pending: [...], applied, rejected, expired,
     next_id, review_due}
Journal: logs/subconscious_audit.log

Usage:
    subconscious_audit.py                    # weekly run (what the scheduler invokes)
    subconscious_audit.py --dry-run          # counts + calls needed; no model call, nothing written
    subconscious_audit.py --max-calls 30     # manual full-history run (step 7 of SIMP-D2-130)
    subconscious_audit.py --report           # per-moment recall/precision + example misses/false fires
    subconscious_audit.py --review [--json]  # pending candidates (JSON carries default rec/why)
    subconscious_audit.py --approve 3 5 --reject 1   # ids or "all"
    subconscious_audit.py --review-done      # the 2-week keep/retire decision was made; clear the due flag
"""

import argparse
import json
import math
import sqlite3
import sys
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from subconscious_recall import normalize, matched_keywords, INDEX_PATH, MIN_PROMPT_WORDS  # noqa: E402
import subconscious_index  # noqa: E402

try:
    from .._common import REPO_ROOT as _REPO_ROOT, COMPACTION_SUMMARY_PREFIX
except ImportError:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from _common import REPO_ROOT as _REPO_ROOT, COMPACTION_SUMMARY_PREFIX

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "memory"))
import hook_state  # noqa: E402

DB_PATH = _REPO_ROOT / "database" / "conversation_history.db"
STATE_PATH = _REPO_ROOT / "database" / "memory" / "subconscious_audit_state.json"
OVERLAY_PATH = subconscious_index.KEYWORDS_PATH
JOURNAL_PATH = _REPO_ROOT / "logs" / "subconscious_audit.log"

MOMENTS = ("correction", "bug_report", "review_request")
LABELS = MOMENTS + ("none",)
BATCH_SIZE = 40
MAX_CALLS_PER_RUN = 5       # weekly unattended cap (~200 prompts)
PROMPT_HEAD = 600           # a long paste is clipped to head + tail for labelling
PROMPT_TAIL = 200
REVIEW_AFTER_DAYS = 14      # first run sets the keep-or-retire review date
ADD_MIN_SUPPORT = 2
ADD_MIN_SESSIONS = 2
ADD_MIN_PRECISION = 0.6
ADD_MAX_WORDS = 5
REMOVE_MIN_FIRES = 3
REMOVE_MAX_PRECISION = 0.4
MAX_PENDING = 10
PENDING_TTL_DAYS = 28

# Rows the transcript stores in the user role that the user did not type as a
# prompt: harness wrappers, skill bodies, interruption markers, compaction
# summaries, and machine-generated review requests.
ARTIFACT_PREFIXES = (
    "<", "Caveat:", "Base directory for this skill", "[Request interrupted",
    COMPACTION_SUMMARY_PREFIX, "Stop hook feedback:",
    "Review this change for security",
)

LABEL_RULES = """You label messages that a user typed to an AI coding agent. For each message decide which ONE moment it is:

- correction: the user says the agent misunderstood, got something wrong, did something they did not ask for, or pushes back on the agent's last answer or action.
- bug_report: the user reports that something in their software is broken, misbehaving, crashing or not working as expected - a symptom they observed - including "still broken" follow-ups.
- review_request: the user asks the agent to review, audit, evaluate or give its opinion on something (code, a plan, a document, a design).
- none: anything else - instructions, feature requests, questions, approvals, chit-chat, pasted material.

If a message fits more than one, pick the one the user most needs handled first. Asking the agent to work on bug tickets is not a bug_report unless the message itself describes a symptom. A user handing back THEIR OWN review (a reviewed or annotated checklist, "I left my comments", "check my answers") is not a review_request - label it by what it contains (bug_report when it reports something broken, otherwise none).

For every label other than none give "signal": the SHORTEST phrase (1-4 words) copied exactly from the message that marks the moment in a way that would mark it in ANY project - for example "incorrect", "that's not what", "why would you", "there's a bug", "not working", "still broken", "can you review". Never a description of the specific subject or symptom ("clips through the ground", "statusline") - those are content, not markers. Copy it verbatim; do not paraphrase. If the moment is clear but no such generic marker exists, or for none, signal is "".

Reply with ONE JSON object and nothing else:
{"labels": [{"id": <id>, "moment": "<correction|bug_report|review_request|none>", "signal": "<phrase or empty>"}, ...]}

Messages (JSON list):
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _today() -> str:
    return datetime.now(timezone.utc).date().isoformat()


def load_state() -> dict:
    state = {}
    if STATE_PATH.exists():
        state = json.loads(STATE_PATH.read_text(encoding="utf-8"))
    for key, default in (("labels", {}), ("pending", []), ("applied", []), ("rejected", []),
                         ("expired", []), ("metrics", {}), ("next_id", 1), ("last_run", None),
                         ("last_run_error", None), ("review_due", None)):
        state.setdefault(key, default)
    return state


def save_state(state: dict) -> None:
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    STATE_PATH.write_text(json.dumps(state, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


def journal(line: str) -> None:
    JOURNAL_PATH.parent.mkdir(exist_ok=True)
    with JOURNAL_PATH.open("a", encoding="utf-8") as f:
        f.write(f"[{_now()}] {line}\n")


# ------------------------------------------------------------------ prompts

def eligible(text: str) -> bool:
    """The hook's own eligibility (subconscious_recall.main) plus transcript
    artifacts the hook never sees as prompts."""
    t = (text or "").strip()
    if not t or t.startswith("/") or len(t.split()) < MIN_PROMPT_WORDS:
        return False
    if hook_state.is_task_notification(t) or hook_state.is_harness_prompt(t):
        return False
    return not t.startswith(ARTIFACT_PREFIXES)


def load_prompts(since: str = None) -> list:
    """[{uuid, session, ts, text}] of eligible user prompts, oldest first."""
    conn = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
    try:
        rows = conn.execute(
            "SELECT uuid, session_id, timestamp, content FROM messages "
            "WHERE role='user' AND kind='text' AND timestamp >= ? ORDER BY timestamp",
            (since or "",)).fetchall()
    finally:
        conn.close()
    return [{"uuid": u, "session": s, "ts": ts, "text": c.strip()}
            for u, s, ts, c in rows if eligible(c)]


def clip(text: str) -> str:
    if len(text) <= PROMPT_HEAD + PROMPT_TAIL:
        return text
    return text[:PROMPT_HEAD] + " [...] " + text[-PROMPT_TAIL:]


# ------------------------------------------------------------------ labelling

def _call_model(prompt: str, model: str = None) -> dict:
    """One headless claude call via the distiller's runner (tests patch this)."""
    import distiller
    return distiller.call_claude(prompt, model=model or distiller.DEFAULT_MODEL)


def label_batch(batch: list, model: str = None) -> dict:
    """uuid -> {moment, signal} for the prompts the reply labelled validly.
    An unknown moment becomes none; a signal not found verbatim (after
    normalisation) in the prompt is dropped — the label stays."""
    items = [{"id": i, "text": clip(p["text"])} for i, p in enumerate(batch)]
    reply = _call_model(LABEL_RULES + json.dumps(items, ensure_ascii=False), model)
    out = {}
    for lab in reply.get("labels", []) if isinstance(reply, dict) else []:
        try:
            p = batch[int(lab.get("id"))]
        except (TypeError, ValueError, IndexError):
            continue
        moment = lab.get("moment") if lab.get("moment") in LABELS else "none"
        signal = str(lab.get("signal") or "").strip()
        if moment == "none" or not normalize(signal) or not matched_keywords(normalize(p["text"]), [signal]):
            signal = ""
        out[p["uuid"]] = {"moment": moment, "signal": signal, "session": p["session"], "ts": p["ts"]}
    return out


def label_new(state: dict, prompts: list, max_calls: int, model: str = None) -> dict:
    """Label unlabelled prompts, at most max_calls batches. Progress is kept in
    state even when a later batch fails; the error is returned, not raised."""
    todo = [p for p in prompts if p["uuid"] not in state["labels"]]
    calls = labelled = 0
    error = None
    for start in range(0, len(todo), BATCH_SIZE):
        if calls >= max_calls:
            break
        batch = todo[start:start + BATCH_SIZE]
        calls += 1
        try:
            got = label_batch(batch, model)
        except Exception as e:
            error = f"{type(e).__name__}: {e}"[:300]
            break
        state["labels"].update(got)
        labelled += len(got)
    return {"unlabelled_before": len(todo), "calls": calls, "labelled": labelled, "error": error,
            "remaining": len(todo) - labelled}


# ------------------------------------------------------------------ evaluation

def load_index() -> dict:
    return json.loads(INDEX_PATH.read_text(encoding="utf-8"))


def fired_moments(norm: str, pieces: list) -> dict:
    """moment -> matched keywords, over every piece that would fire."""
    out = defaultdict(list)
    for p in pieces:
        hits = matched_keywords(norm, p["keywords"])
        if hits and p.get("moment"):
            out[p["moment"]].extend(h for h in hits if h not in out[p["moment"]])
    return dict(out)


def evaluate(index: dict, prompts: list, labels: dict) -> dict:
    pieces = index["pieces"]
    rows = []
    for p in prompts:
        lab = labels.get(p["uuid"])
        if not lab:
            continue
        norm = normalize(p["text"])
        rows.append({"p": p, "norm": norm, "label": lab["moment"], "signal": lab.get("signal", ""),
                     "fired": fired_moments(norm, pieces)})
    metrics = {}
    for m in MOMENTS:
        labelled = [r for r in rows if r["label"] == m]
        fires = [r for r in rows if m in r["fired"]]
        caught = sum(1 for r in labelled if m in r["fired"])
        correct = sum(1 for r in fires if r["label"] == m)
        metrics[m] = {"labelled": len(labelled), "caught": caught,
                      "recall": round(caught / len(labelled), 2) if labelled else None,
                      "fires": len(fires), "correct": correct,
                      "precision": round(correct / len(fires), 2) if fires else None}
    none_rows = [r for r in rows if r["label"] == "none"]
    metrics["none"] = {"labelled": len(none_rows),
                       "fired_on": sum(1 for r in none_rows if r["fired"])}
    active = active_moments(index)
    misses = [r for r in rows if r["label"] in active and r["label"] not in r["fired"]]
    false_fires = [r for r in rows if any(m != r["label"] for m in r["fired"])]
    return {"rows": rows, "metrics": metrics, "misses": misses, "false_fires": false_fires,
            "active": active}


def active_moments(index: dict) -> list:
    """Moments some indexed piece serves. The others are handled by always-on
    rules in CLAUDE.md (SIMP-D2-130: corrections and bug reports share almost no
    wording, so keywords cannot catch them) — still labelled and counted, never
    tuned."""
    return [m for m in MOMENTS if any(p.get("moment") == m for p in index["pieces"])]


def refresh_pending(state: dict, index: dict) -> list:
    """Drop queued candidates the library has moved past: their moment lost its
    pieces, a remove whose keyword is already gone, an add already present.
    Returns the dropped candidates (journaled as STALE)."""
    active = set(active_moments(index))
    current = {(p.get("moment"), normalize(kw)) for p in index["pieces"] for kw in p["keywords"]}
    kept, dropped = [], []
    for c in state["pending"]:
        key = (c["moment"], normalize(c["phrase"]))
        stale = (c["moment"] not in active
                 or (c["action"] == "remove" and key not in current)
                 or (c["action"] == "add" and key in current))
        (dropped if stale else kept).append(c)
    for c in dropped:
        c["dropped_at"] = _now()
        journal(f"STALE #{c['id']} {c['action']} {c['moment']}: \"{c['phrase']}\" — library moved on")
    state["expired"].extend(dropped)
    state["pending"] = kept
    return dropped


def _keyword_stats(rows: list, pieces: list) -> list:
    """[(moment, keyword, fires, correct, sessions)] for every indexed keyword."""
    seen = set()
    stats = []
    for p in pieces:
        m = p.get("moment")
        for kw in p["keywords"]:
            key = (m, normalize(kw))
            if not m or key in seen:
                continue
            seen.add(key)
            hit = [r for r in rows if matched_keywords(r["norm"], [kw])]
            stats.append((m, kw, len(hit), sum(1 for r in hit if r["label"] == m),
                          len({r["p"]["session"] for r in hit})))
    return stats


def _known(state: dict) -> set:
    return {(c["action"], c["moment"], normalize(c["phrase"]))
            for key in ("pending", "applied", "rejected", "expired") for c in state.get(key, [])}


def propose(state: dict, index: dict, ev: dict) -> list:
    """New add/remove candidates, strongest first, capped by queue room."""
    pieces = index["pieces"]
    existing = {(p.get("moment"), normalize(kw)) for p in pieces for kw in p["keywords"]}
    known = _known(state)
    rows = ev["rows"]
    cands = []

    groups = defaultdict(list)
    for r in ev["misses"]:
        phrase = normalize(r["signal"])
        if phrase and len(phrase.split()) <= ADD_MAX_WORDS:
            groups[(r["label"], phrase)].append(r)
    for (m, phrase), hits in groups.items():
        if (m, phrase) in existing or ("add", m, phrase) in known:
            continue
        sessions = len({r["p"]["session"] for r in hits})
        containing = [r for r in rows if matched_keywords(r["norm"], [phrase])]
        precision = sum(1 for r in containing if r["label"] == m) / len(containing) if containing else 0.0
        if len(hits) >= ADD_MIN_SUPPORT and sessions >= ADD_MIN_SESSIONS and precision >= ADD_MIN_PRECISION:
            cands.append({"action": "add", "moment": m, "phrase": phrase, "support": len(hits),
                          "sessions": sessions, "precision": round(precision, 2),
                          "example": hits[-1]["p"]["text"][:120]})

    for m, kw, fires, correct, sessions in _keyword_stats(rows, pieces):
        precision = correct / fires if fires else 1.0
        if fires >= REMOVE_MIN_FIRES and precision <= REMOVE_MAX_PRECISION \
                and ("remove", m, normalize(kw)) not in known:
            wrong = [r for r in rows if matched_keywords(r["norm"], [kw]) and r["label"] != m]
            cands.append({"action": "remove", "moment": m, "phrase": kw, "support": fires,
                          "sessions": sessions, "precision": round(precision, 2),
                          "example": wrong[-1]["p"]["text"][:120] if wrong else ""})

    cands.sort(key=lambda c: (-c["support"], c["action"], c["phrase"]))
    room = max(0, MAX_PENDING - len(state["pending"]))
    return cands[:room]


def default_recommendation(c: dict) -> tuple:
    what = c["moment"].replace("_", " ")
    if c["action"] == "add":
        return "add", f"caught {c['support']} missed {what}s"
    wrong = c["support"] - round(c["precision"] * c["support"])
    return "remove", f"{wrong} of {c['support']} fires not a {what}"


def _expire_pending(state: dict) -> int:
    cutoff = datetime.now(timezone.utc) - timedelta(days=PENDING_TTL_DAYS)
    kept, expired = [], []
    for c in state["pending"]:
        (expired if datetime.fromisoformat(c["queued_at"]) < cutoff else kept).append(c)
    for c in expired:
        c["expired_at"] = _now()
        journal(f"EXPIRE #{c['id']} {c['action']} {c['moment']}: \"{c['phrase']}\"")
    state["expired"].extend(expired)
    state["pending"] = kept
    return len(expired)


def _metrics_line(metrics: dict, active: list) -> str:
    parts = []
    for m in active:
        mm = metrics.get(m, {})
        rec = "-" if mm.get("recall") is None else f"{mm['recall']:.2f}"
        prec = "-" if mm.get("precision") is None else f"{mm['precision']:.2f}"
        parts.append(f"{m} recall {rec} precision {prec} ({mm.get('labelled', 0)} labelled)")
    rules = [f"{m} {metrics.get(m, {}).get('labelled', 0)}" for m in MOMENTS if m not in active]
    if rules:
        parts.append("always-on rules: " + ", ".join(rules))
    return "; ".join(parts)


# ------------------------------------------------------------------ commands

def run(dry_run: bool = False, max_calls: int = MAX_CALLS_PER_RUN, model: str = None,
        since: str = None) -> int:
    state = load_state()
    prompts = load_prompts(since)
    todo = sum(1 for p in prompts if p["uuid"] not in state["labels"])
    needed = math.ceil(todo / BATCH_SIZE)
    if dry_run:
        print(f"eligible prompts: {len(prompts)}; labelled: {len(prompts) - todo}; "
              f"unlabelled: {todo}")
        print(f"model calls needed: {needed} (batches of {BATCH_SIZE}); this run would make "
              f"{min(needed, max_calls)} (cap {max_calls})")
        if state["labels"] and INDEX_PATH.exists():
            ev = evaluate(load_index(), prompts, state["labels"])
            print("current triggers vs existing labels: " + _metrics_line(ev["metrics"], ev["active"]))
        print("DRY RUN — no model call, nothing written.")
        return 0

    n_expired = _expire_pending(state)
    res = label_new(state, prompts, max_calls, model)
    index = load_index()
    stale = refresh_pending(state, index)
    ev = evaluate(index, prompts, state["labels"])
    queued = propose(state, index, ev)
    for c in queued:
        c["id"] = state["next_id"]
        c["queued_at"] = _now()
        state["next_id"] += 1
        journal(f"QUEUE #{c['id']} {c['action']} {c['moment']}: \"{c['phrase']}\" "
                f"support={c['support']} sessions={c['sessions']} precision={c['precision']}")
    state["pending"].extend(queued)
    state["metrics"] = ev["metrics"]
    state["last_run"] = _now()
    if not state["review_due"] and not state.get("review_done_at"):
        state["review_due"] = (datetime.now(timezone.utc).date()
                               + timedelta(days=REVIEW_AFTER_DAYS)).isoformat()
    summary = (f"labelled {res['labelled']} new prompt(s) in {res['calls']} call(s), "
               f"{res['remaining']} left; {len(queued)} queued, {len(state['pending'])} pending; "
               + _metrics_line(ev["metrics"], ev["active"]))
    state["last_run_summary"] = summary
    state["last_run_error"] = ({"at": _now(), "error": res["error"]} if res["error"] else None)
    save_state(state)
    journal((f"ERROR {res['error']} | " if res["error"] else "") + summary)
    if n_expired:
        print(f"EXPIRED {n_expired} stale pending candidate(s) (> {PENDING_TTL_DAYS}d unreviewed)")
    for c in stale:
        print(f"STALE #{c['id']} {c['action']} {c['moment']}: \"{c['phrase']}\" dropped — library moved on")
    for c in queued:
        print(f"QUEUE #{c['id']} {c['action']} {c['moment']}: \"{c['phrase']}\" "
              f"(support={c['support']}, sessions={c['sessions']}, precision={c['precision']})")
    print(summary)
    if res["error"]:
        print(f"ERROR labelling stopped early: {res['error']}", file=sys.stderr)
        return 1
    return 0


def report(limit: int = 10) -> int:
    state = load_state()
    if not state["labels"]:
        print("No labels yet — run the audit first.")
        return 0
    prompts = load_prompts()
    ev = evaluate(load_index(), prompts, state["labels"])
    print(f"labelled prompts: {len(ev['rows'])} (state holds {len(state['labels'])} labels)")
    print("| moment | labelled | caught | recall | fires | correct | precision |")
    print("|---|---|---|---|---|---|---|")
    for m in MOMENTS:
        mm = ev["metrics"][m]
        if m not in ev["active"]:
            print(f"| {m} | {mm['labelled']} | always-on rule, no piece | - | - | - | - |")
            continue
        print(f"| {m} | {mm['labelled']} | {mm['caught']} | {mm['recall']} | {mm['fires']} | "
              f"{mm['correct']} | {mm['precision']} |")
    nm = ev["metrics"]["none"]
    print(f"| none | {nm['labelled']} | - | - | {nm['fired_on']} | - | - |")
    for title, rows in (("MISSES (a moment with pieces happened, none of them fired)", ev["misses"]),
                        ("FALSE FIRES (a piece fired for a different moment)", ev["false_fires"])):
        print(f"\n{title}: {len(rows)}")
        for r in rows[-limit:]:
            fired = ", ".join(f"{m}[{'|'.join(k)}]" for m, k in r["fired"].items()) or "-"
            snippet = " ".join(r["p"]["text"].split())[:110]
            print(f"  {r['p']['ts'][:10]} label={r['label']} signal=\"{r['signal']}\" "
                  f"fired={fired} :: {snippet}")
    if state.get("review_due"):
        print(f"\nkeep-or-retire review due: {state['review_due']}")
    return 0


def _sorted_pending(pending: list) -> list:
    return sorted(pending, key=lambda c: (c["action"] != "remove", c["moment"], c["id"]))


def review(as_json: bool = False) -> int:
    state = load_state()
    if INDEX_PATH.exists() and state["pending"]:
        stale = refresh_pending(state, load_index())
        if stale:
            print(f"DROPPED {len(stale)} stale candidate(s) — library moved on", file=sys.stderr)
            save_state(state)
    pending = _sorted_pending(state["pending"])
    if as_json:
        items = []
        for c in pending:
            rec, why = default_recommendation(c)
            items.append(dict(c, default_rec=rec, default_why=why))
        print(json.dumps({"audit_date": state.get("last_run"), "metrics": state.get("metrics"),
                          "pending": items}, indent=2, ensure_ascii=False))
        return 0
    if not pending:
        print("No pending trigger candidates.")
        return 0
    print(f"{len(pending)} pending trigger candidate(s):")
    for c in pending:
        rec, why = default_recommendation(c)
        print(f"  #{c['id']} {c['action']} {c['moment']}: \"{c['phrase']}\" support={c['support']} "
              f"sessions={c['sessions']} precision={c['precision']} -> {rec} ({why})")
    print("\nResolve with --approve <id|all> [...] and/or --reject <id|all> [...].")
    return 0


def _parse_ids(specs: list, pending_ids: set):
    wanted, errors = set(), []
    for spec in specs or []:
        s = str(spec).strip()
        if s.lower() == "all":
            wanted |= pending_ids
            continue
        try:
            wanted.add(int(s.lstrip("#")))
        except ValueError:
            errors.append(f"ERROR: not an id: {s}")
    return wanted, errors


def load_overlay() -> dict:
    if OVERLAY_PATH.exists():
        return json.loads(OVERLAY_PATH.read_text(encoding="utf-8"))
    return {}


def apply_to_overlay(items: list, index: dict) -> None:
    """add -> the phrase on every piece of that moment; remove -> drop an
    overlay-added phrase, or suppress ("-phrase") a committed default."""
    overlay = load_overlay()
    for c in items:
        for p in index["pieces"]:
            if p.get("moment") != c["moment"]:
                continue
            lst = overlay.setdefault(p["name"], [])
            norms = [normalize(k) for k in lst]
            phrase = normalize(c["phrase"])
            if c["action"] == "add":
                if phrase not in norms:
                    lst.append(c["phrase"])
            elif phrase in norms:
                lst.pop(norms.index(phrase))
            elif any(normalize(k) == phrase for k in p["keywords"]):
                lst.append("-" + c["phrase"])
    OVERLAY_PATH.write_text(json.dumps(overlay, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    subconscious_index.build_index()


def resolve_many(approve_specs: list, reject_specs: list) -> int:
    """Approvals and rejections from ONE invocation, validated before anything
    mutates (the SIMP-D2-067 lesson)."""
    state = load_state()
    index = load_index()
    gone = {c["id"] for c in refresh_pending(state, index)}
    for i in sorted(gone):
        print(f"GONE #{i} — the library moved past it; dropped from the queue")
    pending = {c["id"]: c for c in state["pending"]}
    approve, errors = _parse_ids(approve_specs, set(pending))
    reject, more = _parse_ids(reject_specs, set(pending))
    errors += more
    approve -= gone  # naming a candidate the library moved past is not an error
    reject -= gone
    for i in sorted(approve & reject):
        errors.append(f"ERROR: named in both --approve and --reject: #{i}")
    for i in sorted((approve | reject) - set(pending)):
        errors.append(f"ERROR: not in pending queue: #{i}")
    if errors:
        for line in errors:
            print(line)
        print("Nothing applied — fix the id list and rerun.")
        return 1
    approved = [pending[i] for i in sorted(approve)]
    rejected = [pending[i] for i in sorted(reject)]
    if approved:
        apply_to_overlay(approved, index)
    for verdict, items, stamp, dest in (("APPROVE", approved, "applied_at", "applied"),
                                        ("REJECT", rejected, "rejected_at", "rejected")):
        for c in items:
            c[stamp] = _now()
            state[dest].append(c)
            line = f"{verdict} #{c['id']} {c['action']} {c['moment']}: \"{c['phrase']}\""
            journal(line)
            print(line)
    state["pending"] = [c for c in state["pending"] if c["id"] not in approve | reject]
    save_state(state)
    return 0


def review_done() -> int:
    state = load_state()
    state["review_due"] = None
    state["review_done_at"] = _now()
    save_state(state)
    journal("REVIEW DONE — keep-or-retire decision recorded; due flag cleared")
    print("OK review-due flag cleared")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Subconscious miss audit: label real prompts, score triggers, "
                                             "queue add/remove proposals (SIMP-D2-130)")
    ap.add_argument("--dry-run", action="store_true", help="Counts and calls needed; no model call, nothing written")
    ap.add_argument("--max-calls", type=int, default=MAX_CALLS_PER_RUN,
                    help=f"Model-call cap for this run (default {MAX_CALLS_PER_RUN})")
    ap.add_argument("--model", default=None, help="Model for claude -p (default: the distiller's)")
    ap.add_argument("--since", default=None, help="Only prompts at/after this ISO date")
    ap.add_argument("--report", action="store_true", help="Recall/precision per moment + example misses")
    ap.add_argument("--limit", type=int, default=10, help="With --report: examples per list")
    ap.add_argument("--review", action="store_true", help="List pending candidates")
    ap.add_argument("--json", action="store_true", help="With --review: JSON with default rec/why")
    ap.add_argument("--approve", nargs="+", metavar="ID|all", help="Apply these pending candidates")
    ap.add_argument("--reject", nargs="+", metavar="ID|all", help="Never re-propose these candidates")
    ap.add_argument("--review-done", action="store_true", help="Clear the keep-or-retire review-due flag")
    args = ap.parse_args(argv)
    if args.json and not args.review:
        ap.error("--json is only valid with --review")
    interactive = args.report or args.review or args.approve or args.reject or args.review_done
    try:
        if args.report:
            return report(args.limit)
        if args.review:
            return review(as_json=args.json)
        if args.approve or args.reject:
            return resolve_many(args.approve or [], args.reject or [])
        if args.review_done:
            return review_done()
        return run(dry_run=args.dry_run, max_calls=args.max_calls, model=args.model, since=args.since)
    except Exception as e:
        print(f"ERROR: {type(e).__name__}: {e}", file=sys.stderr)
        if not interactive and not args.dry_run:
            # Record the scheduled-run failure so the digest and doctor surface
            # it instead of it dying silently in the task log.
            try:
                state = load_state()
                state["last_run_error"] = {"at": _now(), "error": f"{type(e).__name__}: {e}"[:300]}
                save_state(state)
            except Exception:
                pass
        return 1


if __name__ == "__main__":
    sys.exit(main())
