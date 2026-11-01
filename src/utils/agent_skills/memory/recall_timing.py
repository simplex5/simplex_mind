"""
Tool: Recall Timing — how long one checkout's memory recall takes per message (SIMP-D1-188)
Purpose: Time the memory-recall hook's decision on each message of a
         recall-eval sample, with the code of a given checkout, on a copy of
         memory.db, so two checkouts' recall can be compared for speed on the
         same messages (one process per checkout).

Usage:
    python recall_timing.py --code-root CHECKOUT --sample SAMPLE.json --db COPY [--repeats 3] [--out FILE.json]

The script puts CHECKOUT/src/utils/agent_skills first on sys.path and imports
that checkout's memory_db, memory_recall, memory_tree and embed_memory; it
imports nothing of its own checkout. Timed per message, inside
memory_db.use_db(COPY): the chain memory_recall's main() runs between reading
the prompt and printing its output: candidates() over the pool its main()
reads (memory_recall.POOL_SCOPE where the checkout has it, else the scope),
the situation terms, the scopes the prompt and turns name (where decide()
takes them) and decide(). The terms are built as live_situation builds them
in both checkouts, with the transcript's last turns replaced by the sample
message's stored turns and the session's touched tickets by its stored
tickets, so nothing reads a transcript or hooks.db; nothing writes hooks.db
or the copy (the access bookkeeping main() does after it prints is not
timed and not run). The prompt's embedding is inside the timed span, as the
live hook pays it; loading the embedding model is not: one warm-up call
first, its time printed apart. A message the hook skips (short_or_command)
is timed too and flagged skipped. --repeats passes over the whole sample
(default 3); per message the median of its repeats.

Refused before any of the checkout's code is imported: a --db that is, holds
or sits inside a live memory store of CHECKOUT or of the main checkout of
its git repository (asked of git, else read from the .git entry; a CHECKOUT
in no repository is refused, since its main checkout cannot be told) (the combined database/memory/memory.db, database/memory.db,
database/memory/you.db, database/memory/scopes/*.db and their folders); then,
once imported, any live store the checkout's own memory_db names.

Output (--out, never an existing file): code root, its git HEAD, the copy's
path and sha256, the sample's sha256, the warm-up seconds, per message {id,
ms, skipped} and summary {n, median_ms, p90_ms, max_ms} over the messages not
skipped. Always one printed line: OK <code-root> n=… median … ms p90 … ms max … ms.

Exit codes: 0 done, 1 refused or stopped, 2 usage.
"""

import argparse
import hashlib
import importlib
import inspect
import json
import statistics
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

DEFAULT_REPEATS = 3
SKILLS_UNDER = Path("src") / "utils" / "agent_skills"
MODULES = ("embed_memory", "memory_db", "memory_tree", "memory_recall")   # embed_memory first, as recall_eval loads it


def _sha256(path: Path) -> str:
    """A file's SHA-256; a folder of stores one digest over '<name>:<file digest>'
    lines in name order (recall_battery._sha256's rule)."""
    path = Path(path)
    if path.is_dir():
        digest = hashlib.sha256()
        for store in sorted(path.glob("*.db")):
            digest.update(f"{store.name}:{_sha256(store)}\n".encode("utf-8"))
        return digest.hexdigest()
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _git(root: Path, *args):
    try:
        res = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, encoding="utf-8",
                             errors="replace", timeout=10)
    except (OSError, subprocess.SubprocessError):
        return None
    return (res.stdout.strip() or None) if res.returncode == 0 else None


def main_checkout(root: Path):
    """The main checkout of the git repository `root` is in: the folder of its
    common git dir (`root` itself unless it is a linked worktree). Asked of
    git; when git gives no answer (not installed, or it fails), read from the
    .git entry itself: a folder's parent, or a worktree's .git file
    (`gitdir: <main>/.git/worktrees/<name>`, its commondir file). None when
    `root` is in no repository at all."""
    common = _git(root, "rev-parse", "--git-common-dir")     # relative to `root` unless absolute
    if common:
        return (Path(root) / common).resolve().parent
    here = Path(root).resolve()
    for folder in (here, *here.parents):
        dot = folder / ".git"
        if dot.is_dir():
            return folder
        if dot.is_file():
            try:
                text = dot.read_text(encoding="utf-8").strip()
            except OSError:
                return None
            if not text.startswith("gitdir:"):
                return None
            gitdir = (folder / text[len("gitdir:"):].strip()).resolve()
            commondir = gitdir / "commondir"
            try:
                common_dir = (gitdir / commondir.read_text(encoding="utf-8").strip()).resolve()
            except OSError:
                common_dir = gitdir.parent.parent if gitdir.parent.name == "worktrees" else gitdir
            return common_dir.parent
    return None


def store_rule_paths(checkout: Path) -> tuple:
    """([live store files], [live store folders]) of a checkout by the layout
    rule, either layout: what its memory code reads when it is not given a copy."""
    db = Path(checkout) / "database"
    files = [db / "memory" / "memory.db", db / "memory.db", db / "memory" / "you.db"]
    scopes = db / "memory" / "scopes"
    if scopes.is_dir():
        files += sorted(scopes.glob("*.db"))
    return files, [db, db / "memory", scopes]


def store_refusal(target: Path, files, folders=()) -> str:
    """Why `target` is not a copy, "" when it may be one: it is a live store
    file, sits inside one's path, or is a folder that is or holds a store or a
    store folder."""
    target = Path(target).resolve()
    for live in files:
        live = Path(live).resolve()
        if target == live:
            return f"is a live memory store ({live})"
        if live in target.parents:
            return f"is inside the path of a live memory store ({live})"
        if target in live.parents:
            return f"is a folder that holds a live memory store ({live})"
    for folder in folders:
        folder = Path(folder).resolve()
        if target == folder or target in folder.parents:
            return f"is or holds a folder of live memory stores ({folder})"
    return ""


def _load(skills: Path) -> dict:
    """The checkout's memory modules, imported from `skills` (its
    src/utils/agent_skills). Raises RuntimeError when a module of that name is
    already loaded from another checkout."""
    for name in MODULES:
        loaded = sys.modules.get(f"memory.{name}")
        source = getattr(loaded, "__file__", None) if loaded is not None else None
        if source and Path(skills).resolve() not in Path(source).resolve().parents:
            raise RuntimeError(f"memory.{name} is already loaded from {source}, not from {skills}")
    if str(skills) not in sys.path:
        sys.path.insert(0, str(skills))
    return {name: importlib.import_module(f"memory.{name}") for name in MODULES}


def _percentile(values: list, q: float) -> float:
    values = sorted(values)
    pos = (len(values) - 1) * q
    lo = int(pos)
    hi = min(lo + 1, len(values) - 1)
    return values[lo] + (values[hi] - values[lo]) * (pos - lo)


def recall_chain(mods: dict, message: dict):
    """The hook's decision for one sample message (the module docstring's
    chain); returns decide()'s result."""
    mr, tree = mods["memory_recall"], mods["memory_tree"]
    prompt, turns, scope = message["prompt"], list(message.get("turns") or []), message.get("scope") or "simplex_mind"
    pool = mr.candidates(set(), getattr(mr, "POOL_SCOPE", scope))
    ids = tree.ticket_ids_in(" ".join([prompt, *turns]))
    ids += [t for t in message.get("tickets") or [] if t not in ids]
    terms = tree.situation(prompt, turns, tree.ticket_facts(ids), tree.term_specificity(mr._resolve(scope)), None)
    extra = {}
    if "named" in inspect.signature(mr.decide).parameters:
        extra["named"] = tree.named_scopes([prompt, *turns])
    return mr.decide(prompt, pool, terms, scope, **extra)


def cmd_time(code_root: Path, sample_path: Path, db: Path, repeats: int, out) -> int:
    code_root = Path(code_root).resolve()
    # Refused by path before any of the checkout's code is imported: the checkout's own stores, and those of
    # the main checkout of its repository (a worktree's main checkout holds the live database).
    main = main_checkout(code_root)
    if main is None:
        # Fail closed: without its main checkout the live database it holds cannot be refused.
        print(f"ERROR cannot tell which checkout holds the live memory of {code_root} (git gives no answer and no "
              f".git is above it); nothing is timed")
        return 1
    for checkout in dict.fromkeys((code_root, main)):
        refused = store_refusal(db, *store_rule_paths(checkout))
        if refused:
            print(f"ERROR --db {db} {refused}; time recall on a copy")
            return 1
    skills = code_root / SKILLS_UNDER
    if not (skills / "memory" / "memory_recall.py").is_file():
        print(f"ERROR {code_root} holds no memory recall code ({SKILLS_UNDER / 'memory' / 'memory_recall.py'})")
        return 1
    if not (Path(db).is_file() or Path(db).is_dir()):
        print(f"ERROR --db {db}: no memory.db copy there")
        return 1
    if out is not None and Path(out).exists():
        print(f"ERROR {out} already exists; the timing never overwrites")
        return 1
    try:
        sample = json.loads(Path(sample_path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        print(f"ERROR cannot read the sample {sample_path}: {e}")
        return 1
    if not isinstance(sample, dict) or sample.get("kind") != "recall-eval-sample":
        print(f"ERROR {sample_path} is not a recall-eval sample (kind recall-eval-sample)")
        return 1
    try:
        mods = _load(skills)
    except (ImportError, RuntimeError) as e:
        print(f"ERROR cannot load the memory code of {code_root}: {e}")
        return 1
    memory_db = mods["memory_db"]
    # Once imported: every live store the checkout's own memory_db names (one before the split names its file).
    files = memory_db._live_store_paths() if hasattr(memory_db, "_live_store_paths") else [memory_db.DB_PATH]
    folders = memory_db._live_store_folders() if hasattr(memory_db, "_live_store_folders") else []
    refused = store_refusal(db, files, folders)
    if refused:
        print(f"ERROR --db {db} {refused}; time recall on a copy")
        return 1
    refused = memory_db.live_store_refusal(out) if out is not None and hasattr(memory_db, "live_store_refusal") else ""
    if refused:
        print(f"ERROR --out {out} {refused}; the timing goes to another file")
        return 1
    mr = mods["memory_recall"]
    messages = list(sample.get("messages") or [])
    db_sha = _sha256(db)
    t0 = time.perf_counter()
    warm = mr._prompt_embedding("warm-up: load the local embedding model")
    warmup = time.perf_counter() - t0
    if warm is None:
        print("ERROR the local embedding model did not load (memory_recall._prompt_embedding gave nothing); recall "
              "would score on keywords alone, so nothing is timed")
        return 1
    print(f"warm-up {warmup:.2f} s (the embedding model load, not in the timings)")
    times = {m["id"]: [] for m in messages}
    try:
        with memory_db.use_db(db):
            for _ in range(repeats):
                for m in messages:
                    start = time.perf_counter()
                    recall_chain(mods, m)
                    times[m["id"]].append((time.perf_counter() - start) * 1000)
    except ValueError as e:
        print(f"ERROR --db {db}: {e}")
        return 1
    per = [{"id": m["id"], "ms": round(statistics.median(times[m["id"]]), 3),
            "skipped": bool(mr.short_or_command(m["prompt"]))} for m in messages]
    timed = [p["ms"] for p in per if not p["skipped"]]
    summary = {"n": len(timed), "median_ms": round(statistics.median(timed), 3) if timed else None,
               "p90_ms": round(_percentile(timed, 0.9), 3) if timed else None,
               "max_ms": round(max(timed), 3) if timed else None}
    if out is not None:
        data = {"version": 1, "kind": "recall-timing", "created_at": datetime.now(timezone.utc).strftime(
                    "%Y-%m-%dT%H:%M:%SZ"),
                "code_root": code_root.as_posix(), "head": _git(code_root, "rev-parse", "HEAD"),
                "db": {"path": Path(db).resolve().as_posix(), "sha256": db_sha},
                "sample": {"path": Path(sample_path).resolve().as_posix(), "sha256": _sha256(sample_path)},
                "repeats": repeats, "warmup_seconds": round(warmup, 3), "messages": per, "summary": summary}
        Path(out).parent.mkdir(parents=True, exist_ok=True)
        with open(out, "w", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(data, indent=1) + "\n")

    def ms(v):
        return "n/a" if v is None else f"{v:.1f}"
    print(f"OK {code_root.as_posix()} n={summary['n']} median {ms(summary['median_ms'])} ms p90 "
          f"{ms(summary['p90_ms'])} ms max {ms(summary['max_ms'])} ms")
    return 0


def _positive(text: str) -> int:
    value = int(text)
    if value < 1:
        raise argparse.ArgumentTypeError("must be 1 or more")
    return value


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(allow_abbrev=False, description="Time one checkout's memory recall per sample message on a memory.db "
                                             "copy (SIMP-D1-188)")
    ap.add_argument("--code-root", type=Path, required=True, help="the checkout whose memory code is timed")
    ap.add_argument("--sample", type=Path, required=True, help="a recall-eval sample file")
    ap.add_argument("--db", type=Path, required=True, help="a memory.db copy (a file, or a folder of stores)")
    ap.add_argument("--repeats", type=_positive, default=DEFAULT_REPEATS,
                    help=f"passes over the whole sample; per message the median (default {DEFAULT_REPEATS})")
    ap.add_argument("--out", type=Path, help="the timing file (JSON); never an existing file")
    args = ap.parse_args(argv)
    return cmd_time(args.code_root, args.sample, args.db, args.repeats, args.out)


if __name__ == "__main__":
    # Run as a script, this file's folder is first on sys.path: dropped, so a bare import inside the
    # timed checkout's code never finds this checkout's module of the same name.
    here = str(Path(__file__).resolve().parent)
    sys.path[:] = [p for p in sys.path if not p or Path(p).resolve() != Path(here)]
    sys.exit(main())
