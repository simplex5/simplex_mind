"""
Tool: Doctor — health validation for the whole brain (SIMP-D2-021)
Purpose: One command that says whether this checkout is actually operational,
         instead of subsystems failing silently into healthy-looking emptiness.

Modes:
    python3 src/utils/agent_skills/doctor.py            # full validation, exit 1 if any check FAILs
    python3 src/utils/agent_skills/doctor.py --status   # compact status page, always exit 0
    python3 src/utils/agent_skills/doctor.py --json     # machine-readable results

Onboarding classification (the config.json untracking seam):
    onboarded    — config.json present with onboarding_complete: true
    fresh_clone  — no config, no projects.yaml, and no recorded tickets/memory → initialize
                   (SETUP.md "Initialize"; scripts/bootstrap.sh, Git Bash on Windows). Empty DB files
                   do not count: session hooks create them before anyone checks (SIMP-L3-002)
    lost_config  — no config but projects.yaml or recorded tickets/memory exist: an established
                   machine pulled the untracking migration → run init.py --mark-onboarded,
                   do NOT re-onboard

Every check returns healthy/warn/fail plus a one-line remediation. Checks are
read-only (sqlite opened with mode=ro) and independent — one broken subsystem
never hides another.
"""

import argparse
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
from pathlib import Path
from typing import Optional

sys_path_entry = str(Path(__file__).parent)
if sys_path_entry not in sys.path:
    sys.path.insert(0, sys_path_entry)

try:
    from ._common import REPO_ROOT, connect_db
except ImportError:
    from _common import REPO_ROOT, connect_db

try:
    from . import project_resolver
except ImportError:
    import project_resolver

try:
    from . import rule_guard
except ImportError:
    import rule_guard

OK, WARN, FAIL = "ok", "warn", "fail"
INFO = "info"        # worth knowing, nothing to do: never counted as a warning or a failure
HOUSE_IDENTITY = ("simplex5", "dev@simplex5.com")


def classify_onboarding(root: Path = REPO_ROOT) -> str:
    """'onboarded' | 'fresh_clone' | 'lost_config' — see module docstring."""
    config = root / "database" / "config.json"
    try:
        if json.loads(config.read_text(encoding="utf-8")).get("onboarding_complete") is True:
            return "onboarded"
    except (OSError, json.JSONDecodeError):
        pass
    if (root / "projects.yaml").exists():
        return "lost_config"
    # A DB file alone is not evidence: the SessionStart/UserPromptSubmit hooks
    # create empty memory.db/tickets.db (and the Stop hook fills
    # conversation_history.db) before anyone checks, so a fresh clone opened in
    # Claude Code looked established (SIMP-L3-002). Only recorded work counts.
    # Memories count in the combined file and in every store of the split
    # layout (SIMP-D1-180), where a fresh clone starts.
    evidence = [
        (root / "database" / "memory" / "memory.db", "memory_entries"),
        (root / "database" / "tickets.db", "tickets"),
    ] + [(path, "memory_entries") for _, path in _split_stores(root)]
    return "lost_config" if any(_has_rows(db, t) for db, t in evidence) else "fresh_clone"


def _combined_memory(root: Path) -> Optional[Path]:
    """<root>/database/memory/memory.db while it is the combined memory file:
    memory_db's layout rule (it holds memory rows, or cannot be read so its
    error shows); None otherwise (missing, empty or no rows: the split
    layout, SIMP-D1-180)."""
    from memory import memory_db
    old = root / "database" / "memory" / "memory.db"
    return old if memory_db._holds_memories(old) else None


def _split_stores(root: Path) -> list:
    """[(scope, path)] of the split layout's memory stores under `root` that
    exist (SIMP-D1-180): 'you', 'simplex_mind', each project <root>/projects.yaml
    registers and every file in the scopes folder, at
    project_resolver.get_memory_db_path's paths (the brain's own taken
    relative to `root`, so a test's root reads its own); each file once."""
    resolver_root = Path(project_resolver._REPO_ROOT)

    def at_root(path) -> Path:
        try:
            return root / Path(path).relative_to(resolver_root)
        except ValueError:
            return Path(path)

    from memory import memory_db
    names = ["you", "simplex_mind"] + [p["name"] for p in _root_projects(root)
                                       if p["name"] not in ("you", "simplex_mind")]
    found, seen = [], set()      # a store whose folder cannot be entered is listed: its check says why (F31)
    for name in names:
        try:
            path = at_root(project_resolver.get_memory_db_path(name))
        except ValueError:
            continue
        if memory_db._store_exists(path) and path not in seen:
            found.append((name, path))
            seen.add(path)
    scopes_dir = at_root(project_resolver.get_memory_scopes_dir())
    try:
        extra = sorted(scopes_dir.glob("*.db")) if scopes_dir.is_dir() else []
    except OSError:
        extra = []
    if extra:
        for path in extra:
            if memory_db._store_exists(path) and path not in seen:
                found.append((path.stem, path))
                seen.add(path)
    return found


def stray_combined(root: Path) -> Optional[str]:
    """The problem text when <root>/database/memory/memory.db holds memories
    while stores that only `simplex memory split` writes hold some too (the
    'you' and simplex_mind stores, the scopes folder, a project that is not
    commit_db; a commit_db project's store can arrive through git before this
    computer splits): code from before the split (an older brain branch)
    made the combined file again, and while it holds rows every tool reads it
    alone (review minor 6, SIMP-D1-180). None otherwise."""
    combined = _combined_memory(root)
    if combined is None:
        return None
    synced = {p["name"] for p in _root_projects(root) if project_resolver.flag_on(p.get("commit_db"))}
    held = [(scope, path) for scope, path in _split_stores(root)
            if scope not in synced and path != combined and _has_rows(path, "memory_entries")]
    if not held:
        return None
    return (f"{combined} holds memories again although memory is split ({', '.join(s for s, _ in held)} "
            f"store(s) hold memories too, e.g. {held[0][1]}): every tool reads only that file while it has rows, "
            f"so the stores' memories are out of recall and new writes land in it (code from before the split, "
            f"such as an older brain branch, made it)")


STRAY_COMBINED_FIX = ("move it out of the way: mv database/memory/memory.db database/memory/archive/stray-memory.db "
                      "(nothing is deleted), then write again any memory in it that the stores lack")


def _has_rows(db_path: Path, table: str) -> bool:
    try:
        if not db_path.exists():
            return False
    except OSError:          # its folder cannot be entered: no evidence either way
        return False
    try:
        return _count_ro(db_path, f"SELECT EXISTS(SELECT 1 FROM {table})")[0] == 1
    except sqlite3.Error:
        return False


def _result(name: str, level: str, detail: str, remedy: str = "") -> dict:
    return {"name": name, "level": level, "detail": detail, "remedy": remedy}


def _count_ro(db_path: Path, query: str):
    con = connect_db(f"file:{db_path.as_posix()}?mode=ro", uri=True)
    try:
        return con.execute(query).fetchone()
    finally:
        con.close()


def _parsed_yaml(root: Path) -> dict:
    yaml_path = root / "projects.yaml"
    if not yaml_path.exists():
        return {}
    return project_resolver._parse_yaml(yaml_path.read_text(encoding="utf-8"))


def check_onboarding(root: Path) -> dict:
    state = classify_onboarding(root)
    if state == "onboarded":
        return _result("onboarding", OK, "complete")
    if state == "fresh_clone":
        return _result("onboarding", FAIL, "fresh clone detected — not initialized yet",
                       "initialize: follow SETUP.md \"Initialize\" (scripts/bootstrap.sh; Git Bash on Windows)")
    return _result("onboarding", FAIL,
                   "config.json missing but projects.yaml or recorded tickets/memory exist (untracking migration)",
                   "run: python3 src/utils/agent_skills/init.py --mark-onboarded (do NOT re-run onboarding)")


def check_projects_yaml(root: Path) -> dict:
    yaml_path = root / "projects.yaml"
    if not yaml_path.exists():
        return _result("projects.yaml", FAIL, "missing",
                       "create projects.yaml per SETUP.md (local config, gitignored)")
    try:
        data = _parsed_yaml(root)
    except Exception as e:
        return _result("projects.yaml", FAIL, f"unparseable ({e})", "fix the YAML syntax")
    issues = []
    if not data.get("machine"):
        issues.append("top-level machine: key missing (ticket IDs need it)")
    # An entry with no branch: is normal: the project layer switches it on with
    # simplex project use, not a brain branch (SIMP-D1-139).
    for name, cfg in (data.get("projects") or {}).items():
        path = cfg.get("path")
        if path and not Path(path).expanduser().exists():
            issues.append(f"project '{name}' path does not exist: {path}")
        elif path and cfg.get("ref_file") and \
                not (Path(path).expanduser() / cfg["ref_file"]).exists():
            # SessionStart injects this file verbatim (SIMP-D2-062); a missing
            # one leaves the session without project instructions.
            issues.append(f"project '{name}' ref_file missing: "
                          f"{Path(path).expanduser() / cfg['ref_file']}")
    if issues:
        return _result("projects.yaml", WARN, "; ".join(issues), "edit projects.yaml")
    n = len(data.get("projects") or {})
    return _result("projects.yaml", OK, f"{n} project(s), machine {data.get('machine')}")


INSTRUCTION_FILES = ("CLAUDE.md", "AGENTS.md")
REF_FILE_MAX_BYTES = 46_080
REF_FILE_MAX_LINES = 800


def check_instruction_files(root: Path) -> dict:
    """SIMP-D1-242: a project's ref file is its only instruction file. A CLAUDE.md or
    AGENTS.md beside it is an extra, unless the ref file has the line
    '- Upstream file kept: `<name>`' (an upstream's file kept in a fork)."""
    try:
        projects = _parsed_yaml(root).get("projects") or {}
    except Exception:   # unparseable: check_projects_yaml reports it
        return _result("instruction files", OK, "no projects")
    if not projects:
        return _result("instruction files", OK, "no projects")
    extras, checked = [], 0
    for name in sorted(projects, key=str):
        cfg = projects[name] if isinstance(projects[name], dict) else {}
        path, ref_file = cfg.get("path"), cfg.get("ref_file")
        if not path or not ref_file or not Path(path).expanduser().exists():
            continue
        checked += 1
        proj = Path(path).expanduser()
        try:
            ref_text = (proj / ref_file).read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            ref_text = ""
        for fname in INSTRUCTION_FILES:
            if fname == ref_file or not (proj / fname).exists():
                continue
            marker = f"- Upstream file kept: `{fname}`"
            if any(line.startswith(marker) for line in ref_text.splitlines()):
                continue
            extras.append(f"{name}: {fname}")
    if extras:
        return _result("instruction files", WARN, "; ".join(extras),
                       "a project's ref file is its only instruction file (docs/rules/120-projects.md, Ref files are agent-agnostic): "
                       "fold anything still needed into the ref file, then git rm the extra file in that project, "
                       "or, for an upstream's file in a fork, add the line '- Upstream file kept: `<name>`' to the ref file")
    return _result("instruction files", OK, f"{checked} project(s), ref file only")


def check_ref_file_size(root: Path) -> dict:
    """SIMP-D1-343: warn when any registered project's ref_file exceeds
    Antigravity CLI's single-read cap (46,080 B / 800 lines)."""
    try:
        projects = _parsed_yaml(root).get("projects") or {}
    except Exception:   # unparseable: check_projects_yaml reports it
        return _result("ref file sizes", OK, "no projects")
    if not projects:
        return _result("ref file sizes", OK, "no projects")
    oversized, checked = [], 0
    for name in sorted(projects, key=str):
        cfg = projects[name] if isinstance(projects[name], dict) else {}
        path, ref_file = cfg.get("path"), cfg.get("ref_file")
        if not path or not ref_file:
            continue
        ref_path = Path(path).expanduser() / ref_file
        try:
            if not ref_path.is_file():
                continue
            raw = ref_path.read_bytes()
        except OSError:
            continue
        checked += 1
        n_bytes = len(raw)
        n_lines = len(raw.splitlines())
        if n_bytes > REF_FILE_MAX_BYTES or n_lines > REF_FILE_MAX_LINES:
            oversized.append(f"{name} ({ref_file}: {n_bytes:,} B / {n_lines} lines)")
    if oversized:
        return _result(
            "ref file sizes",
            WARN,
            "; ".join(oversized),
            "keep each project ref_file under 46,080 B and 800 lines (Antigravity single-read cap; "
            "target <= 20-30 KB) by moving large inventories/maps into docs/code-map.md and linking "
            "from the ref file (docs/rules/120-projects.md)",
        )
    return _result("ref file sizes", OK, f"{checked} project(s), all within 46,080 B / 800 lines")


def check_ticket_dbs(root: Path) -> dict:
    brain_db = root / "database" / "tickets.db"
    if not brain_db.exists():
        return _result("tickets", FAIL, "brain tickets.db missing",
                       "run: python3 src/utils/agent_skills/init.py")
    parts, issues = [], []
    try:
        (n_open,) = _count_ro(brain_db, "SELECT COUNT(*) FROM tickets WHERE status = 'open'")
        parts.append(f"brain: {n_open} open")
    except sqlite3.Error as e:
        issues.append(f"brain DB unreadable ({e})")
    for proj in project_resolver.get_all_projects():
        if proj["name"] == "simplex_mind":
            continue
        db = Path(proj["path"]) / "database" / "tickets.db"
        if not db.exists():
            issues.append(f"{proj['name']}: no tickets.db")
            continue
        try:
            (n_open,) = _count_ro(db, "SELECT COUNT(*) FROM tickets WHERE status = 'open'")
            parts.append(f"{proj['name']}: {n_open} open")
        except sqlite3.Error as e:
            issues.append(f"{proj['name']}: unreadable ({e})")
    if issues:
        return _result("tickets", FAIL, "; ".join(issues + parts),
                       "check project paths in projects.yaml; restore from simplex backup if corrupt")
    return _result("tickets", OK, "; ".join(parts))


def check_memory_db(root: Path):
    """The combined memory.db while it holds memories: one result, as before
    the split. The split layout (SIMP-D1-180): a "memory" result (FAIL when
    the simplex_mind store is missing, which init.py creates), then one
    "memory store <scope>" result per store file: its schema version, its
    integrity_check and foreign_key_check, its entries."""
    db = _combined_memory(root)
    if db is not None:
        try:
            n, last = _count_ro(db, "SELECT COUNT(*), MAX(created_at) FROM memory_entries")
        except sqlite3.Error as e:
            return _result("memory", FAIL, f"unreadable ({e})", "restore from simplex backup")
        stray = stray_combined(root)
        if stray:
            return _result("memory", FAIL, f"{n} entries in the combined file: {stray}", STRAY_COMBINED_FIX)
        return _result("memory", OK, f"{n} entries, last write {str(last)[:10] if last else 'never'}")
    stores = _split_stores(root)
    results = [_check_store(scope, path) for scope, path in stores]
    total = sum(r.pop("entries", 0) or 0 for r in results)
    last = max((x for x in (r.pop("last", None) for r in results) if x), default=None)
    if "simplex_mind" not in [scope for scope, _ in stores]:
        head = _result("memory", FAIL, "the simplex_mind store is missing (memory is one store per scope)",
                       "run: python3 src/utils/agent_skills/init.py")
    else:
        head = _result("memory", OK, f"{total} entries in {len(stores)} store(s), last write "
                                     f"{str(last)[:10] if last else 'never'}")
    return [head] + results


def _check_store(scope: str, path: Path) -> dict:
    """One store file: schema version against memory_db's migrations,
    integrity_check, foreign_key_check, its entries (keys entries and last
    for check_memory_db's total, taken out before the result is shown)."""
    from memory import memory_db
    name = f"memory store {scope}"
    current = memory_db.MIGRATIONS[-1][0]
    try:
        con = connect_db(f"file:{path.as_posix()}?mode=ro", uri=True)
        try:
            (version,) = con.execute("PRAGMA user_version").fetchone()
            (integrity,) = con.execute("PRAGMA integrity_check").fetchone()
            fk_rows = con.execute("PRAGMA foreign_key_check").fetchall()
            n, last = con.execute("SELECT COUNT(*), MAX(created_at) FROM memory_entries").fetchone()
        finally:
            con.close()
    except sqlite3.Error as e:
        return _result(name, FAIL, f"{path}: unreadable ({e})", "restore from simplex backup")
    problems = []
    if integrity != "ok":
        problems.append(f"integrity_check says {integrity!r}")
    if fk_rows:
        problems.append(f"{len(fk_rows)} foreign-key violation(s)")
    if version > current:
        problems.append(f"schema v{version} is newer than this code's v{current}")
    if problems:
        return _result(name, FAIL, f"{path}: " + "; ".join(problems),
                       "restore from simplex backup, or update this checkout")
    detail = f"{n} entries, schema v{version}, integrity and foreign keys clean"
    if version < current:
        result = _result(name, WARN, f"{detail}; behind v{current}",
                         "it migrates on its next open (any simplex memory command)")
    else:
        result = _result(name, OK, detail)
    result.update(entries=n, last=last)
    return result


SPLIT_WORK_DAYS = 7    # a simplex memory split work folder older than this is reported


def _size(path: Path) -> int:
    """Bytes of a file, or of every file under a folder."""
    if path.is_file():
        return path.stat().st_size
    return sum(p.stat().st_size for p in path.rglob("*") if p.is_file())


def _human(size: int) -> str:
    if size < 1024:
        return f"{size} bytes"
    if size < 1024 * 1024:
        return f"{size / 1024:.1f} KiB"
    return f"{size / (1024 * 1024):.1f} MiB"


def check_memory_split_leftovers(root: Path) -> list:
    """What simplex memory split leaves (SIMP-D1-180, piece 4), as INFO: each
    database/memory/split-work/<UTC> folder older than SPLIT_WORK_DAYS days
    (by its name, else its modification time) with its size, and each file in
    database/memory/archive/ (the archived combined file, kept by design).
    [] when there is neither."""
    from datetime import datetime, timedelta, timezone
    memory = root / "database" / "memory"
    out = []
    work = memory / "split-work"
    if work.is_dir():
        cutoff = datetime.now(timezone.utc) - timedelta(days=SPLIT_WORK_DAYS)
        for folder in sorted(p for p in work.iterdir() if p.is_dir()):
            try:
                made = datetime.strptime(folder.name[:16], "%Y%m%d-%H%M%SZ").replace(tzinfo=timezone.utc)
            except ValueError:
                made = datetime.fromtimestamp(folder.stat().st_mtime, timezone.utc)
            if made < cutoff:
                out.append(_result("memory split work", INFO,
                                   f"{folder} ({_human(_size(folder))}), left by simplex memory split on "
                                   f"{made:%Y-%m-%d}",
                                   "nothing needs it once the split is checked; delete the folder when you like"))
    archive = memory / "archive"
    if archive.is_dir():
        for path in sorted(p for p in archive.iterdir() if p.is_file() and p.name.endswith("-memory.db")):
            out.append(_result("memory archive", INFO,
                               f"{path} ({_human(_size(path))}): archived combined memory file, kept by design"))
    return out


def check_memory_ids(root: Path) -> list:
    """A memory id active in two stores of the split layout (SIMP-D1-180,
    ruling #695): it can follow a merge where one computer moved a memory to
    another store while the other edited it. WARN per id, naming both stores;
    OK with two stores or more and none; [] with fewer (or the combined
    file). A store that cannot be read is left to its own check."""
    if _combined_memory(root) is not None:
        return []
    stores = _split_stores(root)
    if len(stores) < 2:
        return []
    where = {}
    for scope, path in stores:
        try:
            con = connect_db(f"file:{path.as_posix()}?mode=ro", uri=True)
            try:
                ids = [r[0] for r in con.execute("SELECT id FROM memory_entries WHERE is_active = 1")]
            finally:
                con.close()
        except sqlite3.Error:
            continue
        for entry_id in ids:
            where.setdefault(entry_id, []).append(f"{scope} ({path})")
    twice = sorted((i, s) for i, s in where.items() if len(s) > 1)
    if not twice:
        return [_result("memory ids", OK, f"no memory id active in two of {len(stores)} stores")]
    return [_result("memory ids", WARN, f"{entry_id} is active in {' and '.join(found)}",
                    "the two rows came from a merge: compare them, keep the right one active and close the "
                    f"other in its store (simplex memory read --id {entry_id} shows one of them only)")
            for entry_id, found in twice]


def check_conversation_db(root: Path) -> dict:
    db = root / "database" / "conversation_history.db"
    if not db.exists():
        return _result("history", FAIL, "conversation_history.db missing",
                       "run: python3 src/utils/agent_skills/init.py")
    try:
        (n_sessions,) = _count_ro(db, "SELECT COUNT(*) FROM sessions")
        (n_messages,) = _count_ro(db, "SELECT COUNT(*) FROM messages")
        (fts,) = _count_ro(db, "SELECT COUNT(*) FROM sqlite_master WHERE name = 'messages_fts'")
        if not fts:
            return _result("history", FAIL, "messages_fts table missing (search broken)",
                           "recreate the DB via init.py, then re-ingest with --force")
        return _result("history", OK, f"{n_sessions} sessions, {n_messages} messages")
    except sqlite3.Error as e:
        return _result("history", FAIL, f"unreadable ({e})", "restore from simplex backup")


def check_memory_sweep(root: Path) -> dict:
    """Weekly retire sweep (SIMP-D2-102): a state file with last_run, last_run_error and pending."""
    state_path = root / "database" / "memory" / "memory_sweep_state.json"
    if not state_path.exists():
        return _result("memory sweep", WARN, "never run (expected before the first weekly cron run)",
                       "run memory_sweep.py manually (simplex memory sweep) or wait for cron")
    try:
        state = json.loads(state_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        return _result("memory sweep", FAIL, f"state file unreadable ({e})",
                       "delete it and re-run memory_sweep.py")
    err = state.get("last_run_error")
    if err:
        return _result("memory sweep", FAIL, f"last cron run failed: {err.get('error', 'unknown')}",
                       "check logs/memory_sweep.log")
    pending = len(state.get("pending", []))
    detail = f"last run {str(state.get('last_run', 'unknown'))[:10]}"
    if pending:
        detail += f", {pending} retire candidates pending review"
    return _result("memory sweep", OK, detail)


# file_sweep.STATE_REL: read here with plain json, file_sweep is not imported
FILE_SWEEP_STATE_REL = "database/file_sweep_state.json"
FILE_SWEEP_STALE_DAYS = 14      # two missed weekly runs


def check_file_sweep(root: Path) -> dict:
    """Weekly file sweep (SIMP-D2-233, rule 640): the weekly memory sweep runs it;
    its state file holds last_run, last_run_summary and last_run_error. Never run
    is OK while the memory sweep has never run either (a fresh machine waits for
    the first weekly run; the memory sweep's own WARN says so), else WARN."""
    name = "file sweep"
    state_path = root / FILE_SWEEP_STATE_REL
    try:
        state = json.loads(state_path.read_text(encoding="utf-8")) if state_path.exists() else {}
        if not isinstance(state, dict):
            raise ValueError(f"not a JSON object: {type(state).__name__}")
    except (OSError, ValueError) as e:
        return _result(name, FAIL, f"state file unreadable ({e})",
                       f"move {FILE_SWEEP_STATE_REL} aside and run: simplex files sweep")
    err = state.get("last_run_error")
    if err:
        error = err.get("error", "unknown") if isinstance(err, dict) else err
        return _result(name, FAIL, f"last run failed: {error}",
                       "run: simplex files sweep (it prints the error; logs/memory_sweep.log has the weekly run)")
    if not state.get("last_run"):
        if not _memory_sweep_ran(root):     # a fresh machine: the first weekly run is still ahead
            return _result(name, OK, "not run yet: waits for the first weekly sweep")
        return _result(name, WARN, "never ran (the weekly memory sweep runs it; simplex files sweep runs it now)")
    day = str(state["last_run"])[:10]
    if _older_than_days(state["last_run"], FILE_SWEEP_STALE_DAYS):
        return _result(name, WARN, f"last run {day}, over {FILE_SWEEP_STALE_DAYS} days ago: the weekly sweep has "
                                   f"not run it; simplex files sweep runs it now")
    pending_val = state.get("pending")
    pending = len(pending_val) if isinstance(pending_val, list) else 0
    summary = str(state.get("last_run_summary") or "").strip()
    if summary:
        updated, n_subs = re.subn(r",\s*\d+\s+pending\s*$", f", {pending} pending", summary)
        detail = f"last run {day}: {updated if n_subs else f'{summary}, {pending} pending'}"
    else:
        detail = f"last run {day}: {pending} pending"
    return _result(name, OK, detail)


def check_repo_consistency(root: Path) -> dict:
    """Tracked file roles, consistency rules, and file-chain couplings (SIMP-D1-325):
    OK when no config exists or all tracked files are classified with 0 hits; WARN on
    warn-severity hits, unclassified files, or broken chain patterns; FAIL on fail-severity
    hits or an invalid config."""
    name = "repo consistency"
    cfg_path = root / "docs" / "repo_consistency.yaml"
    if not cfg_path.exists():
        return _result(name, OK, "no consistency config")
    try:
        from . import repo_consistency
    except ImportError:
        import repo_consistency
    try:
        cfg = repo_consistency.load_config(root)
    except Exception as e:
        return _result(name, FAIL, f"config invalid: {e}", "fix docs/repo_consistency.yaml")

    report = repo_consistency.audit(root, config=cfg)
    fail_count = report["fail_count"]
    warn_count = report["warn_count"]
    unclassified = report["unclassified"]
    broken_chains = report["broken_chains"]
    hits = report["hits"]

    if fail_count > 0:
        fail_hits = [h for h in hits if h["severity"] == "fail"]
        sample = ", ".join(f"{h['rule_id']} ({h['path']}:{h['line']})" for h in fail_hits[:3])
        parts = [f"{fail_count} fail violation(s): {sample}"]
        if warn_count:
            parts.append(f"{warn_count} warn")
        if unclassified:
            parts.append(f"{len(unclassified)} unclassified")
        if broken_chains:
            parts.append(f"{len(broken_chains)} broken chain(s)")
        return _result(name, FAIL, "; ".join(parts), "run: simplex files audit")

    if unclassified or warn_count > 0 or broken_chains:
        parts = []
        if warn_count:
            warn_hits = [h for h in hits if h["severity"] == "warn"]
            sample = ", ".join(f"{h['rule_id']} ({h['path']}:{h['line']})" for h in warn_hits[:3])
            parts.append(f"{warn_count} warn violation(s): {sample}")
        if unclassified:
            sample = ", ".join(unclassified[:3])
            parts.append(f"{len(unclassified)} unclassified file(s): {sample}")
        if broken_chains:
            sample = ", ".join(f"{b['chain_id']} ({b['pattern']})" for b in broken_chains[:3])
            parts.append(f"{len(broken_chains)} broken chain pattern(s): {sample}")
        return _result(name, WARN, "; ".join(parts), "run: simplex files audit")

    return _result(name, OK, f"{report['total_files']} tracked files classified, 0 violations")


def check_file_index(root: Path) -> dict:
    """Per-file SQLite index DB health (SIMP-D1-326): OK when no consistency config
    exists or database/file_index.db is fresh and clean; WARN when missing, stale,
    or holding unclassified files; FAIL on fail-severity audit hits in a fresh index."""
    name = "file index"
    if not (root / "docs" / "repo_consistency.yaml").is_file():
        return _result(name, OK, "no consistency config")
    try:
        from . import file_index
    except ImportError:
        import file_index
    health = file_index.index_health(root)
    status = health["status"]
    if status == "missing":
        return _result(
            name,
            WARN,
            f"database/file_index.db not built yet ({health['tracked_count']} tracked files)",
            "run: simplex files sync",
        )
    if status == "unhealthy":
        parts = []
        if health["fail_hits"]:
            parts.append(f"{health['fail_hits']} fail hit(s)")
        if health["unclassified_count"]:
            parts.append(f"{health['unclassified_count']} unclassified file(s)")
        if health["warn_hits"]:
            parts.append(f"{health['warn_hits']} warn hit(s)")
        level = FAIL if health["fail_hits"] > 0 else WARN
        return _result(
            name,
            level,
            "; ".join(parts) or "index unhealthy",
            "run: simplex files audit && simplex files sync",
        )
    if status == "stale":
        parts = []
        if health["missing_paths"]:
            parts.append(f"{len(health['missing_paths'])} missing")
        if health["extra_paths"]:
            parts.append(f"{len(health['extra_paths'])} extra")
        if health["stale_count"]:
            parts.append(f"{health['stale_count']} stale")
        if health["config_stale"]:
            parts.append("config changed")
        return _result(name, WARN, "; ".join(parts) or "index out of date", "run: simplex files sync")
    return _result(
        name,
        OK,
        f"{health['indexed_count']} tracked files indexed, "
        f"{health['tag_count']} tag rows ({health['manual_tag_count']} manual), "
        f"{health['llm_summary_count']} LLM summaries",
    )


def _memory_sweep_ran(root: Path) -> bool:
    """True when the weekly memory sweep, which runs the file sweep, has a
    last_run (check_memory_sweep reports its own state and errors)."""
    try:
        state = json.loads((root / "database" / "memory" / "memory_sweep_state.json").read_text(encoding="utf-8"))
        return bool(isinstance(state, dict) and state.get("last_run"))
    except (OSError, ValueError):
        return False


def _older_than_days(stamp, days: int) -> bool:
    """True when an ISO time (a naive one read as UTC) is more than `days` ago;
    False when it does not parse."""
    from datetime import datetime, timedelta, timezone
    try:
        at = datetime.fromisoformat(str(stamp).replace("Z", "+00:00"))
    except ValueError:
        return False
    if at.tzinfo is None:
        at = at.replace(tzinfo=timezone.utc)
    return datetime.now(timezone.utc) - at > timedelta(days=days)


def check_venv(root: Path) -> dict:
    if not (root / "venv").is_dir():
        if sys.platform.startswith("win"):
            fix = "run scripts/bootstrap.sh in Git Bash — until venv/ exists the hooks fall back to py"
        else:
            fix = "run scripts/bootstrap.sh — until venv/ exists the hooks fall back to system python3"
        return _result("venv", WARN, "no venv directory", fix)
    try:
        from memory.session_digest import _check_venv_drift, venv_install_command
        issues = _check_venv_drift()
    except Exception as e:
        return _result("venv", WARN, f"drift check failed ({e})", "run doctor from the repo root")
    if issues:
        fix = venv_install_command()
        suffix = f"; run {fix}"   # each DEP MISSING carries the command; doctor names it once, as the remedy
        issues = [i[:-len(suffix)] if i.endswith(suffix) else i for i in issues]
        return _result("venv", WARN, "; ".join(issues), fix)
    return _result("venv", OK, "deps match requirements.txt and requirements-dev.txt")


def check_hooks(root: Path) -> dict:
    settings = root / ".claude" / "settings.json"
    if not settings.exists():
        return _result("hooks", FAIL, ".claude/settings.json missing", "restore it from git")
    try:
        blob = json.dumps(json.loads(settings.read_text(encoding="utf-8")))
    except (OSError, json.JSONDecodeError) as e:
        return _result("hooks", FAIL, f"settings.json unparseable ({e})", "restore it from git")
    required = ["session_digest.py", "protocol_gate.py",
                "conversation_ingest.py", "pretooluse_gate.py", "push_guard.py", "pip_guard.py",
                "rm_guard.py", "memory_recall.py", "evidence_capture.py", "verification_stop.py",
                "agent_guard.py", "doctor_stop.py", "private_data_guard.py", "rule_guard.py",
                "quick_loop_guard.py"]
    missing = [name for name in required if name not in blob]
    if missing:
        return _result("hooks", FAIL, f"not registered: {', '.join(missing)}", "restore .claude/settings.json from git")
    return _result("hooks", OK, "digest, gate, memory-recall, ingest, ticket-gate, push-guard, "
                                "pip-guard, rm-guard, evidence-capture, verify-gate, agent-guard, "
                                "doctor-stop, private-data-guard, rule-guard, quick-loop-guard registered")


_RULE_PATH_RE = re.compile(r"`(docs/rules/[\w.-]+\.md)`")


def check_rule_index(root: Path) -> dict:
    """SIMP-D2-223: every rule file CLAUDE.md's Rule index names and every one
    rule_guard.RULES guards exists. A missing guarded file makes the guard skip it
    (rule-file-missing); a missing indexed one leaves a moment with no rules. A
    CLAUDE.md with no index (an older branch) is OK."""
    name = "rule index"
    try:
        text = (root / "CLAUDE.md").read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        text = ""
    start = text.find("## Rule index")
    if start < 0:
        return _result(name, OK, "no rule index")
    end = text.find("\n## ", start + 1)
    indexed = set(_RULE_PATH_RE.findall(text[start:end if end > 0 else len(text)]))
    guarded = {r["file"] for r in rule_guard.RULES}
    missing = sorted(p for p in indexed | guarded if not (root / p).is_file())
    if missing:
        return _result(name, WARN, f"missing rule files: {', '.join(missing)}",
                       "restore the file from git, or correct CLAUDE.md's Rule index or rule_guard.RULES "
                       "(src/utils/agent_skills/rule_guard.py)")
    return _result(name, OK, f"{len(indexed)} rule files, {len(guarded)} guarded")


def check_db_integrity(root: Path) -> dict:
    """PRAGMA foreign_key_check + integrity_check on every local DB (SIMP-D2-040).
    This is what catches the legacy rename-migration FK breakage on machines
    that hit it (D2 measured healthy 2026-07-29; L1 unverified) — a broken FK
    is invisible until a join goes wrong, so doctor must look for it."""
    dbs = [
        root / "database" / "memory" / "memory.db",
        root / "database" / "tickets.db",
        root / "database" / "conversation_history.db",
        root / "database" / "hooks.db",
        root / "database" / "file_index.db",
    ]
    issues, checked = [], 0
    for db in dbs:
        if not db.exists():
            continue  # presence is the other checks' job
        checked += 1
        try:
            con = connect_db(f"file:{db.as_posix()}?mode=ro", uri=True)
            try:
                fk_rows = con.execute("PRAGMA foreign_key_check").fetchall()
                (integrity,) = con.execute("PRAGMA integrity_check").fetchone()
            finally:
                con.close()
            if fk_rows:
                issues.append(f"{db.name}: {len(fk_rows)} foreign-key violation(s)")
            if integrity != "ok":
                issues.append(f"{db.name}: integrity_check says {integrity!r}")
        except sqlite3.Error as e:
            issues.append(f"{db.name}: unreadable ({e})")
    if issues:
        return _result("db integrity", FAIL, "; ".join(issues),
                       "restore from simplex backup, or write the repair migration (SIMP-D2-045)")
    return _result("db integrity", OK, f"{checked} database(s): FKs + integrity clean")


def check_hook_events(root: Path) -> dict:
    """hooks.db observability (SIMP-D2-038): recent degraded outcomes are a
    real signal — a permanently broken check looks identical to a quiet one
    without this. Absence of the DB is normal before the first hook run."""
    db = root / "database" / "hooks.db"
    if not db.exists():
        return _result("hook events", OK, "no hooks.db yet (created on first hook run)")
    try:
        (n_degraded,) = _count_ro(
            db, "SELECT COUNT(*) FROM hook_events "
                "WHERE outcome = 'degraded' AND created_at > datetime('now', '-7 days')")
        (last,) = _count_ro(db, "SELECT MAX(created_at) FROM hook_events")
        detail = f"last event {last or 'never'}"
        if n_degraded:
            return _result("hook events", WARN,
                           f"{n_degraded} degraded outcome(s) in the last 7 days; {detail}",
                           "inspect: SELECT * FROM hook_events WHERE outcome='degraded' ORDER BY id DESC")
        return _result("hook events", OK, detail)
    except sqlite3.Error as e:
        return _result("hook events", FAIL, f"hooks.db unreadable ({e})",
                       "delete database/hooks.db — it is rebuilt on the next prompt")


_UUID_RE = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")


def check_tab_project(root: Path) -> dict:
    """Whether Claude Code hands the SessionStart hook its process id
    (SIMP-D2-211): a tab keeps its project across /clear only through
    CLAUDE_PID, an undocumented variable. Reads the newest SessionStart trace
    row of the last 7 days written after a /clear by a real session (a UUID
    session id; a hand-run hook's made-up id is ignored). Never FAIL."""
    name = "tab project"
    db = root / "database" / "hooks.db"
    if not db.exists():
        return _result(name, OK, "no hooks.db yet (created on first hook run)")
    try:
        con = connect_db(f"file:{db.as_posix()}?mode=ro", uri=True)
        try:
            rows = con.execute(
                "SELECT session_id, reason FROM hook_events WHERE hook = 'session_digest' "
                "AND check_name = 'session_start' AND reason LIKE 'source=clear %' "
                "AND created_at > datetime('now', '-7 days') ORDER BY id DESC").fetchall()
        finally:
            con.close()
    except sqlite3.Error as e:
        return _result(name, WARN, f"hooks.db unreadable ({e})", "see the hook events line")
    reason = next((r for s, r in rows if isinstance(s, str) and _UUID_RE.fullmatch(s)), None)
    if reason is None:
        return _result(name, OK, "no /clear seen in 7 days")
    words = dict(w.split("=", 1) for w in str(reason).split() if "=" in w)
    if words.get("pid") == "missing" or words.get("why") == "no-process-key":
        return _result(name, WARN,
                       "Claude Code did not hand the SessionStart hook a usable CLAUDE_PID: a tab takes "
                       "the machine setting at /clear (SIMP-D2-211)",
                       "check the newest session_digest / session_start row in database/hooks.db")
    return _result(name, OK, f"newest /clear had CLAUDE_PID (why={words.get('why', 'unknown')})")


def check_agy_tab_anchor(root: Path) -> dict:
    """Whether Antigravity CLI root SessionStart found an interactive `agy`
    ancestor process (SIMP-D1-348): a tab keeps its project across /clear and
    /resume through `agy_tab`, keyed on that ancestor's pid + start time.
    Reads the newest real Antigravity root SessionStart trace row in 7 days
    (UUID session id; ignores `subagent`, `suppressed`, and non-UUID test ids).
    Never FAIL."""
    name = "agy tab anchor"
    db = root / "database" / "hooks.db"
    if not db.exists():
        return _result(name, OK, "no hooks.db yet (created on first hook run)")
    try:
        con = connect_db(f"file:{db.as_posix()}?mode=ro", uri=True)
        try:
            rows = con.execute(
                "SELECT session_id, reason FROM hook_events WHERE hook = 'session_digest' "
                "AND check_name = 'session_start' AND reason LIKE '% agy_anchor=%' "
                "AND created_at > datetime('now', '-7 days') ORDER BY id DESC").fetchall()
        finally:
            con.close()
    except sqlite3.Error as e:
        return _result(name, WARN, f"hooks.db unreadable ({e})", "see the hook events line")
    picked = None
    for s, r in rows:
        if not (isinstance(s, str) and _UUID_RE.fullmatch(s)):
            continue
        words = dict(w.split("=", 1) for w in str(r).split() if "=" in w)
        if words.get("agy_anchor") in ("subagent", "suppressed"):
            continue
        picked = words
        break
    if picked is None:
        return _result(name, OK, "no Antigravity SessionStart seen in 7 days")
    if picked.get("agy_anchor") == "missing":
        return _result(
            name,
            WARN,
            "Antigravity SessionStart could not find an interactive agy ancestor process: "
            "a tab loses its project on /clear (SIMP-D1-348)",
            "check the newest session_digest / session_start row in database/hooks.db",
        )
    return _result(
        name,
        OK,
        f"newest Antigravity SessionStart had tab anchor (why={picked.get('why', 'unknown')})",
    )


def check_git_identity(root: Path) -> dict:
    def _config(key):
        try:
            r = subprocess.run(["git", "-C", str(root), "config", key],
                               capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=5)
            return r.stdout.strip()
        except Exception:
            return ""
    name, email = _config("user.name"), _config("user.email")
    if not name or not email:
        return _result("git identity", FAIL, "user.name/user.email unset (commits will fail attribution)",
                       f"git config user.name {HOUSE_IDENTITY[0]} && git config user.email {HOUSE_IDENTITY[1]}")
    if (name, email) != HOUSE_IDENTITY:
        return _result("git identity", WARN, f"{name} <{email}> (house convention is "
                       f"{HOUSE_IDENTITY[0]} <{HOUSE_IDENTITY[1]}> — ignore if this is your own fork)")
    return _result("git identity", OK, f"{name} <{email}>")


def _current_branch(root: Path) -> str:
    try:
        r = subprocess.run(["git", "-C", str(root), "branch", "--show-current"],
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=5)
        return r.stdout.strip()
    except Exception:
        return ""


def _active_setting(root: Path):
    """(name, valid) for the `active_project` key of <root>/database/config.json;
    (None, False) when there is none. Read as project_resolver.get_active_setting
    reads it (an unreadable file counts as none) and judged as is_valid_project_name
    judges it, against <root>/projects.yaml: a slug registered there. The implicit
    simplex_mind entry is never in the file, so it is never valid by itself."""
    try:
        data = json.loads((root / "database" / "config.json").read_text(encoding="utf-8"))
    except Exception:
        return None, False
    name = data.get("active_project") if isinstance(data, dict) else None
    if not isinstance(name, str) or not name:
        return None, False
    try:
        registered = name in (_parsed_yaml(root).get("projects") or {})
    except Exception:
        registered = False
    return name, bool(project_resolver._PROJECT_NAME_RE.fullmatch(name)) and registered


def check_active_project(root: Path) -> dict:
    """The active-project setting (project layer spec 9, SIMP-D1-121)."""
    name, valid = _active_setting(root)
    if name is None:
        return _result("active project", OK, "none — branch mode")
    if not valid:
        return _result("active project", WARN,
                       f"{name} is not a registered project (or not a slug); sessions ignore it and "
                       "fall back to the branch",
                       f"simplex project use {name} with a registered name, or simplex project use --clear")
    branch = _current_branch(root)
    if branch and branch != "develop":
        return _result("active project", WARN,
                       f"{name} is set while the brain is on {branch}; the setting overrides the branch",
                       "git checkout develop")
    return _result("active project", OK, f"{name} (from database/config.json)")


def check_config_branches(root: Path) -> dict:
    """Local branches that track database/config.json (project layer spec 6): checking
    one out overwrites the local, ignored file and switching back deletes it, erasing
    the onboarding flag and active_project. archive/* branches are counted only."""
    name = "config.json branches"

    def _git(*args):
        return subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=5)
    try:
        refs = _git("for-each-ref", "--format=%(refname:short)", "refs/heads")
        if refs.returncode != 0:
            return _result(name, WARN, "cannot list local branches", "run doctor inside the git repo")
        tracking = [b for b in refs.stdout.split()
                    if _git("cat-file", "-e", f"{b}:database/config.json").returncode == 0]
    except Exception as e:
        return _result(name, WARN, f"cannot probe branches ({type(e).__name__})", "run doctor inside the git repo")
    archived = [b for b in tracking if b.startswith("archive/")]
    live = [b for b in tracking if not b.startswith("archive/")]
    if live:
        return _result(name, WARN,
                       f"{len(live)} branch(es) track database/config.json: {', '.join(live)}",
                       "never check them out (git erases the local config.json); "
                       "archive: git branch -m <name> archive/<name>")
    detail = "none"
    if archived:
        detail += f" ({len(archived)} archived branches carry it; never check them out)"
    return _result(name, OK, detail)


def _has_no_manifest(root: Path, project: str) -> bool:
    """True when <root>/projects.yaml registers `project` and it has no manifest
    file; a manifest error counts as having one (the record check reports it)."""
    from project_relay import core
    try:
        cfg = (_parsed_yaml(root).get("projects") or {}).get(project)
        if not isinstance(cfg, dict):
            return False
        return core.manifest_path({"name": project, **cfg}) is None
    except Exception:
        return False


def check_generation_record(root: Path) -> dict:
    """database/generated.json, what `simplex project use` generated (project layer
    spec 7, SIMP-D2-179): readable, every generated project matching its manifest
    and the generated files (projects sit side by side since plan step C12a, so
    another project generated beside the setting's is normal), and the project the
    setting names generated when it has a manifest. The record and the files are
    the generator's own paths; the setting is <root>'s."""
    name = "generation record"
    from project_relay import generated, generator
    setting, valid = _active_setting(root)
    setting = setting if valid else None
    try:
        record = generator.read_record()
    except generator.GeneratorError as e:
        why = re.search(r"is damaged \((.*)\); move it aside", str(e))
        return _result(name, WARN, f"database/generated.json is damaged ({why.group(1) if why else e})",
                       f"move it aside and run simplex project use {setting or '<name>'} again "
                       "(the ticket gate reads MCP edit tools from it)")
    entries = sorted(record["generated"])
    problems, remedies = [], []
    if setting and setting not in entries and not _has_no_manifest(root, setting):
        # a project with no manifest has nothing to generate (a setting from before plan step C8)
        if not entries and not Path(generated.GENERATED_JSON).exists():
            problems.append(f"no record, while the active_project setting is {setting}")
        else:
            problems.append(f"the active_project setting {setting} is not generated")
        remedies.append(f"simplex project use {setting} (or simplex project use --clear)")
    for project in entries:
        diffs = generator.check(project)
        if diffs:
            more = f" (+{len(diffs) - 1} more)" if len(diffs) > 1 else ""
            problems.append(f"{project} - {diffs[0]}{more}")
            remedies.append(f"simplex project use {project}")
    if problems:
        return _result(name, WARN, "; ".join(problems), "; ".join(remedies))
    if not entries:
        if setting and _has_no_manifest(root, setting):
            return _result(name, OK, f"none ({setting} has no manifest: nothing to generate)")
        return _result(name, OK, "none (nothing generated)")
    return _result(name, OK, f"{len(entries)} project(s) generated ({', '.join(entries)}) - "
                             "every file and key matches")


# ── project layer readiness (plan step C9, SIMP-L3-062; memory #263: all OK in branch mode) ──

_VERSION_CODE = "print('%d.%d.%d' % sys.version_info[:3])"
_WINDOWS = sys.platform.startswith("win")


def _cut(names, shown: int) -> str:
    """`a, b, c +N more`: at most `shown` names."""
    text = ", ".join(names[:shown])
    return text + (f" +{len(names) - shown} more" if len(names) > shown else "")


def _root_projects(root: Path) -> list:
    """The projects <root>/projects.yaml registers, as resolver dicts
    (project_resolver.load_projects builds them the same way)."""
    projects = []
    for name, cfg in (_parsed_yaml(root).get("projects") or {}).items():
        cfg = cfg if isinstance(cfg, dict) else {}
        projects.append({"name": name, "path": str(Path(str(cfg.get("path", ""))).expanduser()),
                         "ticket_prefix": cfg.get("ticket_prefix", name.upper()[:4]),
                         "ref_file": cfg.get("ref_file"), "branch": cfg.get("branch"),
                         "manifest": cfg.get("manifest"), "commit_db": cfg.get("commit_db", False)})
    return projects


def _python_version(exe, imports: str, *flags: str):
    """(version text, None) when `exe` runs `imports` and prints its version,
    else (None, why). Never raises."""
    try:
        r = subprocess.run([str(exe), *flags, "-c", f"{imports}; {_VERSION_CODE}"], capture_output=True,
                           text=True, encoding="utf-8", errors="replace", timeout=10)
    except subprocess.TimeoutExpired:
        return None, "took longer than 10 s"
    except (OSError, ValueError) as e:
        return None, f"{type(e).__name__}: {e}"
    version = _version_tuple(r.stdout)
    if r.returncode != 0 or version is None:
        lines = (r.stderr or "").strip().splitlines()
        return None, lines[-1].strip() if lines else f"exited {r.returncode}"
    return ".".join(str(part) for part in version), None


def _relay_path(root: Path, project: str, checks):
    """The path the relay last resolved for one of `checks` (hooks.db check
    names `<event>/<command id>`, as core.run_event logs them) of `project`,
    from <root>/database/hooks.db (read-only); None when there is no hooks.db
    or no row.

    Accepted limit: the caller judges a failed relay start from the logged
    path's shape (not absolute = the reason it could not start). A relative
    folder on the agent hook's PATH can therefore read as "could not start", and a
    launch that found the program but then failed reads OK."""
    db = root / "database" / "hooks.db"
    if not checks or not db.exists():
        return None
    prefix = f"project={project} path="
    marks = ", ".join("?" for _ in checks)
    try:
        con = connect_db(f"file:{db.as_posix()}?mode=ro", uri=True)
        try:
            rows = con.execute(f"SELECT reason FROM hook_events WHERE hook = 'project_relay' "
                               f"AND check_name IN ({marks}) ORDER BY id DESC LIMIT 200",
                               sorted(checks)).fetchall()
        finally:
            con.close()
    except sqlite3.Error:
        return None
    for (reason,) in rows:
        if not isinstance(reason, str) or not reason.startswith(prefix):
            continue
        # core.run_event logs `path=<resolved> repeat=<bool>` or `path=<resolved>: <failure>`
        m = re.match(r"(.*?)(?: repeat=(?:True|False)$|: (?=could not start|timed out|exited|answered))",
                     reason[len(prefix):])
        if m:
            return m.group(1)
    return None


def _manifest_file(project: dict) -> str:
    named = project.get("manifest")
    return str(Path(str(project.get("path", ""))).expanduser() / (named or "simplex.yaml"))


def _hermes_skills_dir() -> Path:
    """Hermes's user skills folder ($HERMES_HOME/skills, else platform default)."""
    from project_relay import generator
    return generator.hermes_skills_dir(home=Path.home())


def _required_skill_installed(skill: str) -> bool:
    """True when `skill`'s SKILL.md exists under Claude Code, Hermes, or Antigravity user skills."""
    from project_relay import generator
    return generator.required_skill_installed(skill, home=Path.home())


def check_project_manifest(root: Path) -> dict:
    """The active project's manifest and what it needs on this machine (project
    layer spec 9): its project Python, its programs (and whether the relay found
    the same ones), its requires: and its systems file."""
    name = "project manifest"
    setting, valid = _active_setting(root)
    if not valid:
        return _result(name, OK, "none — branch mode")
    from project_relay import core, generator, manifest
    project = generator._registered(setting) or next(
        (p for p in _root_projects(root) if p["name"] == setting), {"name": setting, "path": ""})
    try:
        spec = manifest.load(project)
    except core.ManifestError as e:
        return _result(name, FAIL, f"{setting}: {e}",
                       f"fix {_manifest_file(project)} (simplex project use {setting} checks it again)")
    if spec is None:
        systems = manifest.systems_path(project)
        if systems.exists():
            return _result(name, OK, f"{setting}: no manifest; systems file {systems}")
        return _result(name, WARN, f"{setting}: no systems file at {systems}; the digest shows no systems for it",
                       "create it (the project's section of its old brain branch's database/memory/systems.md)")
    problems = []      # (problem, fix)
    version = None
    python = spec.hooks.python
    if python is not None:
        if not Path(python).is_file():
            problems.append((f"project python {python} not found", f"create the project's venv at {python}"))
        else:
            version, why = _python_version(python, "import sys")
            if version is None:
                problems.append((f"project python {python} does not run ({why})",
                                 f"repair the project's venv at {python}"))
    found = []
    for program in manifest._parse(spec.manifest).get("programs") or []:
        resolved = shutil.which(program)
        if not resolved:
            problems.append((f"program {program} not found on PATH", f"install {program} or put it on PATH"))
            continue
        refused = core._program_refused(program)
        if refused:
            problems.append((refused, f"name {program}'s .exe in programs:"))
            continue
        found.append(f"{program}={resolved}")
        checks = {f"{cmd.event}/{cmd.id}" for cmds in spec.hooks.hooks.values() for cmd in cmds
                  if cmd.run == "program" and cmd.program == program}
        last = _relay_path(root, setting, checks)
        if last and not os.path.isabs(last):       # path= then holds why it could not start
            problems.append((f"relay could not start {program} ({last}), doctor finds {resolved}",
                             f"put {program} on the agent hook's PATH"))
        elif last and os.path.normcase(last) != os.path.normcase(resolved):
            problems.append((f"relay resolved {program} to {last}, doctor to {resolved}",
                             f"make {program} resolve to one path on the agent hook's PATH and the shell's"))
    for skill in spec.requires.skills:
        if not _required_skill_installed(skill):     # SIMP-D2-184, SIMP-D1-330
            problems.append((
                f"required skill {skill} not found in user skills "
                "(~/.claude/skills, ~/.hermes/skills, ~/.gemini/antigravity-cli/skills)",
                f"install the skill {skill} into your AI CLI's skills folder "
                f"(e.g. ~/.claude/skills/{skill}, ~/.hermes/skills/{skill}, or "
                f"~/.gemini/antigravity-cli/skills/{skill})",
            ))
    for program in spec.requires.programs:
        if not shutil.which(program):
            problems.append((f"required program {program} not found on PATH", f"install {program}"))
    if not spec.systems.exists():
        problems.append((f"no systems file at {spec.systems}", f"create {spec.systems}"))
    if problems:
        more = f" (+{len(problems) - 1} more)" if len(problems) > 1 else ""
        return _result(name, WARN, f"{setting} - {problems[0][0]}{more}", problems[0][1])
    required = len(spec.requires.skills) + len(spec.requires.programs)
    return _result(name, OK, f"{setting} - manifest ok; python {version or 'none'}; "
                             f"programs {_cut(found, 3) or 'none'}; requires {required} present; "
                             f"systems {spec.systems.name}")


def _brain_python(root: Path):
    """(path, note) of the interpreter the hooks run (.claude/settings.json):
    the venv's (venv/Scripts/python.exe on Windows, venv/bin/python elsewhere),
    else `py` on Windows (SIMP-L3-050) and python3 elsewhere, on PATH. The path
    is None when it is not found."""
    if _WINDOWS:
        venv = root / "venv" / "Scripts" / "python.exe"
        if venv.is_file():
            return str(venv), ""
        return shutil.which("py"), "fallback: no venv, py as the hooks run it on Windows"
    venv = root / "venv" / "bin" / "python"
    if venv.is_file():
        return str(venv), ""
    return shutil.which("python3"), "fallback: no venv"


def check_brain_python(root: Path) -> dict:
    """The brain's hook interpreter starts with -S (the relay's standard-library
    start) and is Python 3.10 or newer (pyproject requires-python)."""
    name = "brain python"
    remedy = "SETUP-WINDOWS.md" if _WINDOWS else "scripts/bootstrap.sh"
    exe, note = _brain_python(root)
    if exe is None:
        return _result(name, FAIL, "no py on PATH" if _WINDOWS else "no venv and no python3 on PATH", remedy)
    shown = f"{exe} ({note})" if note else exe
    version, why = _python_version(exe, "import sys, json", "-S")
    if version is None:
        return _result(name, FAIL, f"{shown} does not run with -S ({why})", remedy)
    if _version_tuple(version) < (3, 10):
        return _result(name, FAIL, f"{shown} is Python {version}; the brain needs 3.10 or newer", remedy)
    return _result(name, OK, f"{shown} ({version}, -S ok)")


RELAY_EVENTS = ("SessionStart", "UserPromptSubmit", "PreToolUse", "PostToolUse", "Stop", "SubagentStop")


def check_relay_registration(root: Path) -> dict:
    """.claude/settings.json registers the project relay on its six events with
    an empty matcher, and the ticket gate and evidence capture on ^mcp__
    (project layer spec 4.1, 5.1). Other entries are never unexpected."""
    name = "relay"
    remedy = "restore .claude/settings.json from git"
    settings = root / ".claude" / "settings.json"
    if not settings.exists():
        return _result(name, FAIL, ".claude/settings.json missing", remedy)
    try:
        hooks = json.loads(settings.read_text(encoding="utf-8")).get("hooks")
    except (OSError, ValueError, AttributeError) as e:
        return _result(name, FAIL, f"settings.json unparseable ({type(e).__name__})", remedy)

    def registered(event: str, script: str, matchers) -> bool:
        entries = hooks.get(event) if isinstance(hooks, dict) else None
        for entry in entries if isinstance(entries, list) else []:
            if not isinstance(entry, dict) or entry.get("matcher", "") not in matchers:
                continue
            for hook in entry.get("hooks") if isinstance(entry.get("hooks"), list) else []:
                if isinstance(hook, dict) and script in str(hook.get("command", "")):
                    return True
        return False
    missing = [f"project_relay/claude_code.py on {event}" for event in RELAY_EVENTS
               if not registered(event, "project_relay/claude_code.py", ("", None))]
    if not registered("PreToolUse", "tickets/pretooluse_gate.py", ("^mcp__",)):
        missing.append("tickets/pretooluse_gate.py on PreToolUse ^mcp__")
    if not registered("PostToolUse", "evidence_capture.py", ("^mcp__",)):
        missing.append("evidence_capture.py on PostToolUse ^mcp__")
    if missing:
        return _result(name, FAIL, f"not registered: {', '.join(missing)}", remedy)
    return _result(name, OK, f"registered on {len(RELAY_EVENTS)} events; ticket gate and evidence capture on ^mcp__")


GENERATED_PATHS = (".claude/agents/demo--role.md", ".agents/agents/demo--role.md",
                   ".agents/model_map.local.json", ".claude/skills/demo--proc/SKILL.md",
                   ".hermes/agents/demo--role.md", ".hermes/model_map.local.json",
                   ".hermes/skills/demo--proc/SKILL.md", ".mcp.json",
                   ".claude/settings.local.json", "database/generated.json", "database/generated-backup/x")


def _ignore_sources(stdout: str) -> dict:
    """{path: (source, line, pattern)} from `git check-ignore -v -z` output: four
    NUL-ended fields per path, so neither a drive colon in a Windows source path
    nor a tab or quote in a name can split a record wrongly."""
    fields = stdout.split("\0")
    matches = {}
    for i in range(0, len(fields) - 3, 4):
        source, line, pattern, path = fields[i:i + 4]
        matches[path] = (source, line, pattern)
    return matches


def check_generated_ignored(root: Path) -> dict:
    """git ignores every path `simplex project use` generates (project layer
    spec 7, 8 rule 7): a sample path per .gitignore pattern, each matched by the
    repo's own .gitignore (ruling R4 of plan step C12a). A match that comes only
    from .git/info/exclude or a global excludes file is a WARN: the generator's
    per-clone exclude block would otherwise hide a broken tracked rule, and the
    block does not travel with a branch."""
    name = "generated paths ignored"
    try:
        # Bytes in: a text-mode pipe on Windows writes "\r\n", and git reads the "\r" as part of the path.
        p = subprocess.run(["git", "-C", str(root), "-c", "core.fsmonitor=false", "check-ignore", "--no-index",
                            "-v", "-z", "--stdin"], input=("\0".join(GENERATED_PATHS) + "\0").encode("utf-8"),
                           capture_output=True, timeout=10)
        r = subprocess.CompletedProcess(p.args, p.returncode, p.stdout.decode("utf-8", "replace"),
                                        p.stderr.decode("utf-8", "replace"))
    except Exception as e:
        return _result(name, WARN, f"cannot run git check-ignore ({type(e).__name__})",
                       "run doctor inside the git repo")
    if r.returncode not in (0, 1):
        lines = (r.stderr or "").strip().splitlines()
        return _result(name, WARN, f"cannot run git check-ignore ({lines[0] if lines else r.returncode})",
                       "run doctor inside the git repo")
    matches = _ignore_sources(r.stdout)
    # -v also prints a path whose deciding pattern is a negation (`!x`): that path is not ignored
    missing = [p for p in GENERATED_PATHS if p not in matches or matches[p][2].startswith("!")]
    if missing:
        return _result(name, FAIL, f"not ignored: {', '.join(missing)}", "restore .gitignore from git")
    elsewhere = [f"{p} only by {matches[p][0]}:{matches[p][1]} ({matches[p][2]})"
                 for p in GENERATED_PATHS if matches[p][0] != ".gitignore"]
    if elsewhere:
        return _result(name, WARN, f"not ignored by .gitignore: {'; '.join(elsewhere)}",
                       ".gitignore must carry every generated pattern: restore .gitignore from git")
    return _result(name, OK, f"{len(GENERATED_PATHS)} generated path patterns ignored by .gitignore")


def check_changeover(root: Path) -> dict:
    """The registered projects still in branch mode, and which ones `simplex
    project use` would refuse (project layer spec 6, 9). Always OK: the
    expected state until their migration (plan step C13, memory #263)."""
    name = "changeover"
    from project_relay import changeover, core
    projects = _root_projects(root)
    if not projects:
        return _result(name, OK, "no registered projects")
    groups = {"manifest": [], "branch": [], "neither": [], "unknown": []}
    refused = []
    for project in projects:
        try:
            if core.manifest_path(project) is not None:
                groups["manifest"].append(project["name"])
                continue
            branch = project.get("branch")
            if branch and not str(branch).startswith("-") and changeover._git(
                    root, "rev-parse", "--verify", "--quiet", f"refs/heads/{branch}").returncode == 0:
                refuses = changeover.refusal(project, repo=root)   # may raise: counted once, as unknown
                groups["branch"].append(project["name"])
                if refuses:
                    refused.append(project["name"])
            else:
                groups["neither"].append(project["name"])
        except Exception:
            groups["unknown"].append(project["name"])
    detail = (f"{len(projects)} project(s): {len(groups['manifest'])} with a manifest, "
              f"{len(groups['branch'])} in branch mode")
    if groups["branch"]:
        detail += f" ({_cut(groups['branch'], 6)})"
    if groups["neither"]:
        detail += f", {len(groups['neither'])} with no manifest, no branch"
    if groups["unknown"]:
        detail += f", {len(groups['unknown'])} unknown ({_cut(groups['unknown'], 6)})"
    if refused:
        detail += f"; project use would refuse {len(refused)}: {_cut(refused, 6)}"
    return _result(name, OK, detail)


def check_project_repos(root: Path) -> dict:
    """Unpushed commits in the registered project repos (plan step C13b Part C,
    SIMP-D2-191): the current branch only, its commits ahead of its upstream or,
    with no upstream, its commits on no remote. Read-only and never fetches, so a
    clone behind its origin is not seen. Left out: the brain's own entry, a
    missing path, a folder that is no git repo or has no remote, a ref file whose
    `- Pushing:` line is `never`, a detached HEAD. A WARN at most."""
    name = "project repos"
    try:
        from . import push_guard
    except ImportError:
        import push_guard
    brain = root.resolve()
    checked, unpushed = 0, []
    for project in _root_projects(root):
        path = Path(project["path"])
        if project["name"] == "simplex_mind" or project["path"] in ("", ".") or not path.is_dir():
            continue

        def _git(*args):
            return subprocess.run(["git", "-C", str(path), *args], capture_output=True, text=True,
                                  encoding="utf-8", errors="replace", timeout=5)
        try:
            if path.resolve() == brain:
                continue
            remotes = _git("remote")
            if remotes.returncode != 0 or not remotes.stdout.split():
                continue
            if push_guard.pushing_rule(project)[0] == push_guard.PUSHING_NEVER:
                continue
            head = _git("symbolic-ref", "--short", "-q", "HEAD")
            branch = head.stdout.strip()
            if head.returncode != 0 or not branch:
                continue   # detached HEAD
            upstream = _git("rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}").returncode == 0
            count = (_git("rev-list", "--count", "@{u}..HEAD") if upstream
                     else _git("rev-list", "--count", "HEAD", "--not", "--remotes"))
            if count.returncode != 0:
                continue   # no commit yet
            ahead = int(count.stdout.strip())
        except (OSError, subprocess.SubprocessError, ValueError):
            continue
        checked += 1
        if ahead:
            where = branch if upstream else f"{branch} (no upstream)"
            unpushed.append(f"{project['name']} {where} {ahead} unpushed")
    if unpushed:
        return _result(name, WARN, f"{len(unpushed)} of {checked} project repo(s) with a remote: "
                                   + ", ".join(unpushed),
                       "push per each ref file's Pushing line (git -C <path> push origin <branch>); "
                       "a clone behind its origin is not shown (no fetch)")
    return _result(name, OK, f"{checked} project repo(s) with a remote: nothing unpushed")


def check_project_db_git(root: Path) -> list:
    """Each `commit_db: true` project (SIMP-D1-180) whose merge driver or
    hooks are missing on this computer (the second computer after cloning):
    WARN with the setup command. OK when every one is wired; [] when no
    project commits its databases."""
    try:
        from . import project_db_git
    except ImportError:
        import project_db_git
    projects = [p for p in _root_projects(root)
                if p["name"] != "simplex_mind" and project_resolver.flag_on(p.get("commit_db"))]
    if not projects:
        return []
    out = []
    for project in projects:
        state = project_db_git.local_state(project)
        command = project_db_git.setup_command(project["name"])
        if state["repo"]:
            # The setup refuses a missing folder or one that is no git repo: the repo comes first.
            path = project["path"]
            if Path(path).is_dir() and any(Path(path).iterdir()):   # git will not clone into a folder with files
                remedy = (f"git cannot clone into a folder that is not empty: move {path} aside, clone the "
                          f"project's repo to {path}, copy back what the clone lacks, then {command}")
            else:
                remedy = f"clone the project's repo to {path} (or correct its path in projects.yaml), then {command}"
            out.append(_result("project databases", WARN, f"{project['name']}: {state['repo']}", remedy))
            continue
        problems = project_db_git.local_problems(state)
        if problems:
            out.append(_result("project databases", WARN,
                               f"{project['name']}: on this computer " + "; ".join(problems), command))
    if not out:
        out.append(_result("project databases", OK, f"{_cut([p['name'] for p in projects], 5)}: merge driver and "
                                                     f"hooks set on this computer"))
    return out


def _local_mcp_servers(root: Path) -> list:
    """The MCP servers in ~/.claude.json's local scope for the brain folder.
    Raises OSError or ValueError when the file exists but cannot be read."""
    path = Path.home() / ".claude.json"
    if not path.exists():
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    entries = data.get("projects") if isinstance(data, dict) else None
    if not isinstance(entries, dict):
        return []
    from project_relay import generator
    wanted = {generator._norm(str(root)), generator._norm(str(root.resolve()))}
    for key, entry in entries.items():
        if isinstance(key, str) and generator._norm(key) in wanted and isinstance(entry, dict):
            servers = entry.get("mcpServers")
            return sorted(servers) if isinstance(servers, dict) else []
    return []


def check_machine_content(root: Path) -> dict:
    """Machine-level skills, agents and the brain folder's local-scope MCP
    servers that no registered manifest names under requires: (project layer
    spec 3.8, 9): to be decided at each project's migration (plan step C13).
    Accepted limit: Claude Code rewrites ~/.claude.json often, so a read that
    lands mid-write gives a one-off `cannot read ~/.claude.json` WARN."""
    name = "machine-level content"
    claude = Path.home() / ".claude"
    skills_dir, agents_dir = claude / "skills", claude / "agents"
    # A skill is a folder holding SKILL.md itself: that leaves out ~/.claude/skills/synced,
    # Claude's account-wide sync, whose skills sit one level further down (SIMP-D2-184).
    skills = sorted(d.name for d in skills_dir.iterdir()
                    if d.is_dir() and not d.name.startswith(".") and (d / "SKILL.md").is_file()
                    ) if skills_dir.is_dir() else []
    agents = sorted(f.stem for f in agents_dir.glob("*.md")
                    if f.is_file() and not f.name.startswith(".")) if agents_dir.is_dir() else []
    try:
        servers = _local_mcp_servers(root)
    except (OSError, ValueError) as e:
        return _result(name, WARN, f"cannot read ~/.claude.json ({type(e).__name__}: {e})",
                       "repair or move aside ~/.claude.json (Claude Code rewrites it)")
    expected = set()
    projects = _root_projects(root)
    for project in projects:
        try:
            from project_relay import manifest
            spec = manifest.load(project, projects)
        except Exception:
            continue
        if spec is not None:
            expected.update(spec.requires.skills)
    unexpected_skills = [s for s in skills if s not in expected]
    n = len(unexpected_skills) + len(agents) + len(servers)
    if not n:
        n_expected = len([s for s in skills if s in expected])
        return _result(name, OK, "none outside requires:" + (f" ({n_expected} expected)" if n_expected else ""))
    parts = [f"{label} {_cut(items, 4)}" for label, items in
             (("skills", unexpected_skills), ("agents", agents), ("MCP servers", servers)) if items]
    listed = "; ".join(parts)
    _, valid = _active_setting(root)
    if not valid:
        return _result(name, OK, f"{n} item(s) to decide at migration (plan step C13): {listed}")
    return _result(name, WARN, f"{n} item(s) outside any manifest: {listed}",
                   "move each into a project's manifest (procedures, roles, mcp_servers) or name it under requires:")


def check_statusline(root: Path) -> dict:
    """The live statusline ~/.claude/statusline.sh against the repo's reference
    copy scripts/statusline.sh (SIMP-D2-143: an edit to either is copied to the
    other), compared with CRLF read as LF. Optional, so never FAIL (SIMP-L3-050)."""
    name = "statusline"
    repo, live = root / "scripts" / "statusline.sh", Path.home() / ".claude" / "statusline.sh"
    if not live.is_file():
        return _result(name, OK, 'not installed (optional; SETUP.md "Statusline")')
    if not repo.is_file():
        return _result(name, OK, "scripts/statusline.sh not on this branch: nothing to compare")
    try:
        same = live.read_bytes().replace(b"\r\n", b"\n") == repo.read_bytes().replace(b"\r\n", b"\n")
    except OSError as e:
        return _result(name, WARN, f"cannot read the statusline copies ({type(e).__name__}: {e})",
                       "check the permissions of ~/.claude/statusline.sh and scripts/statusline.sh")
    if same:
        return _result(name, OK, "~/.claude/statusline.sh matches scripts/statusline.sh")
    return _result(name, WARN, "~/.claude/statusline.sh differs from scripts/statusline.sh",
                   "copy the one you want over the other: cp scripts/statusline.sh ~/.claude/statusline.sh "
                   "(an edit made in the live copy goes the other way and is committed)")


def check_agy_statusline(root: Path) -> dict:
    """The live Antigravity CLI statusline ~/.gemini/antigravity-cli/statusline.sh
    against scripts/agy_statusline.sh (SIMP-D2-275), CRLF normalized to LF.
    Optional, so never FAIL and OK when not installed."""
    name = "agy statusline"
    repo = root / "scripts" / "agy_statusline.sh"
    live = Path.home() / ".gemini" / "antigravity-cli" / "statusline.sh"
    if not live.is_file():
        return _result(name, OK, "not installed (optional)")
    if not repo.is_file():
        return _result(name, OK, "scripts/agy_statusline.sh not on this branch: nothing to compare")
    try:
        same = live.read_bytes().replace(b"\r\n", b"\n") == repo.read_bytes().replace(b"\r\n", b"\n")
    except OSError as e:
        return _result(name, WARN, f"cannot read the agy statusline copies ({type(e).__name__}: {e})",
                       "check the permissions of ~/.gemini/antigravity-cli/statusline.sh and scripts/agy_statusline.sh")
    if same:
        return _result(name, OK, "~/.gemini/antigravity-cli/statusline.sh matches scripts/agy_statusline.sh")
    return _result(name, WARN, "~/.gemini/antigravity-cli/statusline.sh differs from scripts/agy_statusline.sh",
                   "copy the one you want over the other: cp scripts/agy_statusline.sh "
                   "~/.gemini/antigravity-cli/statusline.sh (an edit made in the live copy goes the other way "
                   "and is committed)")


def check_agy_hooks(root: Path) -> dict:
    """Antigravity CLI lifecycle hooks config .agents/hooks.json (SIMP-D2-276):
    must parse cleanly and register all 5 lifecycle events via antigravity_hooks.py."""
    name = "agy hooks"
    adapter = root / "src" / "utils" / "agent_skills" / "antigravity_hooks.py"
    hooks_file = root / ".agents" / "hooks.json"
    if not adapter.exists() and not hooks_file.exists():
        return _result(name, OK, "Antigravity hooks not on this branch")
    if not hooks_file.exists():
        return _result(name, WARN, ".agents/hooks.json missing",
                       "restore or create .agents/hooks.json from git")
    try:
        data = json.loads(hooks_file.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError("root must be a JSON object")
    except (OSError, json.JSONDecodeError, ValueError) as e:
        return _result(name, FAIL, f".agents/hooks.json unparseable ({e})",
                       "restore .agents/hooks.json from git")
    required_events = ("SessionStart", "PreInvocation", "PreToolUse", "PostToolUse", "Stop")
    present_events = set()
    for val in data.values():
        if isinstance(val, dict):
            present_events.update(val.keys())
    missing = [ev for ev in required_events if ev not in present_events]
    if "antigravity_hooks.py" not in json.dumps(data):
        missing.append("antigravity_hooks.py")
    if missing:
        return _result(name, FAIL, f"not registered in .agents/hooks.json: {', '.join(missing)}",
                       "restore .agents/hooks.json from git")
    return _result(name, OK, "SessionStart, PreInvocation, PreToolUse, PostToolUse, Stop registered via antigravity_hooks.py")


_AGY_RULE_MAX_BYTES = 24_000


def check_agy_config(root: Path) -> dict:
    """Antigravity CLI skills and rule overflow config (SIMP-D2-287):
    verifies .agents/skills.json (.claude/skills) and .agents/rules/agents-overflow*.md."""
    name = "agy config"
    if not (root / ".agents").is_dir() and not (root / "src" / "utils" / "agent_skills" / "antigravity_agents.py").is_file():
        return _result(name, OK, "Antigravity config not on this branch")

    fails, warns, remedies = [], [], []
    skills_file = root / ".agents" / "skills.json"
    if not skills_file.is_file():
        warns.append(".agents/skills.json missing")
        remedies.append("restore .agents/skills.json from git")
    else:
        try:
            data = json.loads(skills_file.read_text(encoding="utf-8"))
            entries = data.get("entries") if isinstance(data, dict) else None
            if not isinstance(entries, list):
                fails.append(".agents/skills.json invalid structure (expected object with entries list)")
                remedies.append("restore .agents/skills.json from git")
            elif not any(isinstance(e, dict) and e.get("path") == ".claude/skills" for e in entries):
                fails.append(".agents/skills.json missing .claude/skills entry")
                remedies.append("restore .agents/skills.json from git")
        except (OSError, json.JSONDecodeError, ValueError) as e:
            fails.append(f".agents/skills.json unparseable ({e})")
            remedies.append("restore .agents/skills.json from git")

    agents_md = root / "AGENTS.md"
    agents_bytes = agents_md.stat().st_size if agents_md.is_file() else 0
    rules_dir = root / ".agents" / "rules"
    overflow_files = sorted(rules_dir.glob("agents-overflow*.md")) if rules_dir.is_dir() else []
    if agents_bytes > _AGY_RULE_MAX_BYTES and not overflow_files:
        warns.append(f"AGENTS.md exceeds {_AGY_RULE_MAX_BYTES} bytes but .agents/rules/agents-overflow*.md is missing")
        remedies.append("run: simplex agents sync")
    for p in overflow_files:
        size = p.stat().st_size
        if size == 0 or size > _AGY_RULE_MAX_BYTES:
            fails.append(f".agents/rules/{p.name} is {'empty' if size == 0 else f'{size} bytes (> {_AGY_RULE_MAX_BYTES})'}")
            remedies.append("run: simplex agents sync")

    if fails:
        return _result(name, FAIL, "; ".join(fails + warns), "; ".join(dict.fromkeys(remedies)))
    if warns:
        return _result(name, WARN, "; ".join(warns), "; ".join(dict.fromkeys(remedies)))
    overflow_desc = f"{len(overflow_files)} overflow rule chunk(s)" if overflow_files else "no overflow needed"
    return _result(name, OK, f".agents/skills.json (.claude/skills); {overflow_desc}")


def _tree_upkeep_state(root: Path) -> dict:
    """The memory tree upkeep's own record (SIMP-D1-147), written by every
    real memory_tree_backfill.maintain run: {"tree_maintain": {at, summary,
    error}, "build": {draft, status, ...}}; {} when missing or unreadable."""
    try:
        state = json.loads((root / "database" / "memory" / "memory_tree_state.json").read_text(encoding="utf-8"))
        return state if isinstance(state, dict) else {}
    except (OSError, ValueError):
        return {}


def check_memory_tree(root: Path) -> dict:
    """The memory tree on this machine (SIMP-L3-044 item 3, SIMP-D1-147): the
    weekly memory sweep builds it once memory_tree.TREE_BUILD_READY, files
    every new memory and reports what waits in unsorted. WARN when it should be built and is not,
    when memories stay unplaced on a built tree (those of a scope projects.yaml
    does not register are named, not warned about), or when the last upkeep
    recorded an error. Read-only; a missing memory.db is check_memory_db's."""
    name = "memory tree"
    from memory import memory_tree
    # The combined file when there is one, and every store of the split layout (SIMP-D1-180).
    old = root / "database" / "memory" / "memory.db"
    status = memory_tree.tree_status(([old] if old.exists() else []) + [p for _, p in _split_stores(root)])
    if not status["success"]:
        return _result(name, WARN, f"unreadable ({status['error']})", "restore from simplex backup")
    if not status["exists"]:
        return _result(name, OK, "no memory.db yet")
    if not status["active"]:
        return _result(name, OK, "no memories yet (each new memory is filed when it is written)")
    if not status["built"]:
        if not memory_tree.TREE_BUILD_READY:
            return _result(name, OK, "not built yet: the first build is switched off (memory_tree."
                                     "TREE_BUILD_READY); the weekly memory sweep builds it once it is on")
        return _result(name, WARN, "not built yet",
                       "the weekly memory sweep builds it; to build now: simplex memory tree maintain")
    tree_state = _tree_upkeep_state(root)
    build = tree_state.get("build") if isinstance(tree_state.get("build"), dict) else {}
    upkeep = tree_state.get("tree_maintain") if isinstance(tree_state.get("tree_maintain"), dict) else {}
    if build.get("status") == "in_progress":
        return _result(name, WARN, f"first build incomplete ({status['nodes']} node(s) so far, draft "
                                   f"{build.get('draft')})" + (f": {upkeep['error']}" if upkeep.get("error") else ""),
                       "the weekly memory sweep finishes it from that draft; to finish now: "
                       "simplex memory tree maintain")
    last = str(upkeep.get("at") or "")[:10] or "never"
    detail = (f"{status['nodes']} node(s), {status['placed']} of {status['active']} active memories placed, "
              f"{status['unsorted']} in unsorted, last upkeep {last}")
    # A memory of a scope projects.yaml no longer registers cannot be filed:
    # reported, never warned about (SIMP-D1-147).
    # 'you' and 'simplex_mind' since SIMP-D1-180; 'global' in a file no writer has opened since (pre-v8).
    known = {"simplex_mind", "you", "global"} | {p["name"] for p in _root_projects(root)}
    unregistered = {s: n for s, n in status["unplaced_scopes"].items() if s not in known}
    if unregistered:
        detail += (f"; {sum(unregistered.values())} in unregistered scope(s) {', '.join(sorted(unregistered))} "
                   "(not in projects.yaml): not filed")
    unplaced = status["active"] - status["placed"] - sum(unregistered.values())
    error = upkeep.get("error")
    if not unplaced and not error:
        return _result(name, OK, detail)
    remedy = []
    if unplaced:
        remedy.append(f"{unplaced} unplaced: the weekly memory sweep files them; to file now: "
                      "simplex memory tree maintain")
    if error:
        remedy.append(f"the last upkeep failed ({error}): see logs/memory_sweep.log, then "
                      "simplex memory tree maintain")
    return _result(name, WARN, detail, "; ".join(remedy))


def check_branch_mapping(root: Path) -> dict:
    branch = _current_branch(root)
    if not branch:
        return _result("branch", WARN, "cannot determine current branch", "run doctor inside the git repo")
    setting, valid = _active_setting(root)
    if valid:
        return _result("branch", OK, f"{branch} — active project from setting: {setting}")
    if branch in ("master", "main", "develop"):
        return _result("branch", OK, f"{branch} — no active project (brain/SIMP mode)")
    for name, cfg in (_parsed_yaml(root).get("projects") or {}).items():
        if cfg.get("branch") == branch:
            return _result("branch", OK, f"{branch} — active project: {name}")
    return _result("branch", WARN, f"{branch} is not mapped to any project in projects.yaml",
                   "add a projects.yaml entry, checkout a mapped branch (git checkout <branch>) "
                   "or set a project (simplex project use <name>)")


def check_closure_guard(root: Path) -> dict:
    """Closure guard health (SIMP-D2-063): guard constants importable and the
    ticket DBs carry the current schema — origin (v2), user_facing (v3),
    merged_into (v4, SIMP-D2-155: findings, groups, merge), the
    'consideration' type in the tickets CHECK (v5, SIMP-D2-157 — no new
    column, so it is read from the table's DDL), size (v6, SIMP-D1-200:
    the size track of delegated work) and fast_base (v7, SIMP-D1-208: the
    commit a fast build is unchecked since). A DB on an older
    level is not a failure — it migrates on its next ticket_db connection —
    but it is worth seeing, since the guard can't protect rows it can't see."""
    try:
        sys.path.insert(0, str(root / "src" / "utils" / "agent_skills" / "tickets"))
        from ticket_db import VALID_STATUSES, VALID_ORIGINS, TERMINAL_STATUSES  # noqa: F401
        if 'pending_user_verification' not in VALID_STATUSES:
            return _result("closure-guard", FAIL,
                           "pending_user_verification missing from VALID_STATUSES",
                           "restore ticket_db.py from git")
    except Exception as e:
        return _result("closure-guard", FAIL, f"ticket_db guard imports broken ({e})",
                       "restore ticket_db.py from git")
    v1, v2 = [], []
    dbs = [("brain", root / "database" / "tickets.db")]
    for proj in project_resolver.get_all_projects():
        if proj["name"] == "simplex_mind":
            continue
        dbs.append((proj["name"], Path(proj["path"]) / "database" / "tickets.db"))
    for name, db in dbs:
        if not db.exists():
            continue
        try:
            cols = {r[1] for r in _count_ro_all(db, "PRAGMA table_info(tickets)")}
            ddl = _count_ro_all(db, "SELECT sql FROM sqlite_master "
                                    "WHERE type='table' AND name='tickets'")
            current = ({"origin", "user_facing", "merged_into", "size", "fast_base"} <= cols
                       and "'consideration'" in ((ddl[0][0] if ddl else '') or ''))
            (v2 if current else v1).append(name)
        except sqlite3.Error:
            v1.append(f"{name} (unreadable)")
    detail = (f"v7 schema (origin, user_facing/checklist, findings/groups/merged, "
              f"consideration type, size, fast_base): {', '.join(v2) or 'none'}")
    if v1:
        return _result("closure-guard", WARN,
                       f"{detail}; awaiting migration: {', '.join(v1)}",
                       "any ticket operation on that project migrates it (runs on connect)")
    return _result("closure-guard", OK, detail)


def _count_ro_all(db_path: Path, query: str):
    con = connect_db(f"file:{db_path.as_posix()}?mode=ro", uri=True)
    try:
        return con.execute(query).fetchall()
    finally:
        con.close()


def check_master_develop_only(root: Path) -> dict:
    """master must never carry develop-only dirs such as testing/ (SIMP-D2-080):
    git_commit.py merge-master strips them and push_guard denies a dirty
    master push, so a hit here means someone merged by hand."""
    found = []
    for d in ("testing",):
        try:
            out = subprocess.run(["git", "-C", str(root), "ls-tree", "-d", "master", d],
                                 capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=5)
        except Exception as e:
            return _result("master develop-only", WARN, f"cannot probe master ({type(e).__name__})",
                           "run from a git checkout")
        if out.returncode != 0:
            return _result("master develop-only", OK, "no master branch to probe")
        if out.stdout.strip():
            found.append(d)
    if found:
        return _result("master develop-only", WARN,
                       f"master carries {', '.join(f'{d}/' for d in found)} (develop-only)",
                       "git checkout master && git rm -r testing && git commit; next time use git_commit.py merge-master")
    return _result("master develop-only", OK, "master carries no develop-only dirs")


def check_ingest_discovery(root: Path) -> dict:
    """The brain's own transcript directory must resolve (SIMP-D2-147): when it
    does not, every ingest run finds 0 files there and exits 0."""
    try:
        from conversation import conversation_ingest
        unresolved = conversation_ingest.brain_dir_unresolved()
        resolved = [d for d in conversation_ingest._default_source_dirs() if d.is_dir()]
    except Exception as e:
        return _result("ingest discovery", WARN, f"cannot measure ({type(e).__name__}: {e})",
                       "run doctor from the repo root with the venv's python")
    if unresolved:
        return _result("ingest discovery", WARN,
                       conversation_ingest.BRAIN_DIR_UNRESOLVED.format(root=conversation_ingest._REPO_ROOT),
                       "compare the folder names in ~/.claude/projects with conversation_ingest."
                       "_transcript_dirs_for; ignore if Claude Code was never launched from this directory")
    return _result("ingest discovery", OK, f"{len(resolved)} transcript dir(s) resolved")


def check_ingest_freshness(root: Path) -> dict:
    """Is the conversation DB keeping up with the transcripts (SIMP-D2-147)?
    WARN when a source directory holds a message more than 15 minutes old that
    the DB does not. The measure is conversation_ingest.ingest_health, which
    the session digest prints too."""
    try:
        from conversation import conversation_ingest
        health = conversation_ingest.ingest_health(root / "database" / "conversation_history.db")
    except Exception as e:
        return _result("ingest freshness", WARN, f"cannot measure ({type(e).__name__}: {e})",
                       "run: python3 src/utils/agent_skills/conversation/conversation_ingest.py")
    if not health["db"]:
        return _result("ingest freshness", OK, "no conversation DB to compare (see history)")
    if health["stale"]:
        detail = "; ".join(f"{conversation_ingest.format_lag(s['behind_seconds'])} behind {s['dir']} "
                           f"({s['file']})" for s in health["stale"])
        return _result("ingest freshness", WARN, f"conversation DB is {detail}",
                       "run: python3 src/utils/agent_skills/conversation/conversation_ingest.py — if it "
                       "ingests nothing, check logs/conversation_ingest.log and the Stop hook / scheduled task")
    return _result("ingest freshness", OK,
                   f"{len(health['dirs'])} transcript dir(s) within "
                   f"{conversation_ingest.INGEST_STALE_SECONDS // 60} min of the DB")


def _version_tuple(text: str):
    """(2, 1, 291) from '2.1.291 (Claude Code)' — compared as numbers, so
    2.1.291 < 2.1.1000. None when the text holds no dotted version."""
    m = re.search(r"\d+(?:\.\d+)+", text or "")
    return tuple(int(part) for part in m.group(0).split(".")) if m else None


def check_local_ci(root: Path) -> dict:
    """simplex ci posts this machine's result as a GitHub commit status (SIMP-L3-059).
    Without a gh login it cannot: a WARN, never a failure — a CI runner has no login."""
    try:
        from . import local_ci
    except ImportError:
        import local_ci
    problem = local_ci.gh_problem()   # an authenticated API call, the same test simplex ci uses
    if problem is None:
        return _result("local ci", OK, f"gh logged in (reports as {local_ci.os_context()})")
    return _result("local ci", WARN,
                   "gh not found / not logged in — simplex ci cannot report; run: gh auth login", problem)


def check_pixelbrowse(root: Path) -> dict:
    """The pixelbrowse skill's tools (SIMP-L3-083): pixelshot and a browser. Optional,
    so a machine without them gets INFO, never a warning."""
    try:
        from . import pixelbrowse
    except ImportError:
        import pixelbrowse
    ready, detail = pixelbrowse.status()
    return _result("pixelbrowse", OK if ready else INFO, detail)


def check_hermes(root: Path) -> list:
    """Optional Hermes CLI runtime wiring (SIMP-D1-319): OK when not wired, else
    hermes hooks, hermes relay, hermes settings, hermes plugin, hermes widget."""
    try:
        from .hermes_bridge import doctor_checks
    except ImportError:
        from hermes_bridge import doctor_checks
    return doctor_checks.check_hermes(sys.modules[__name__], root)


CHECKS = [
    check_onboarding,
    check_projects_yaml,
    check_instruction_files,
    check_ref_file_size,
    check_ticket_dbs,
    check_closure_guard,
    check_memory_db,
    check_memory_split_leftovers,
    check_memory_ids,
    check_conversation_db,
    check_ingest_discovery,
    check_ingest_freshness,
    check_memory_sweep,
    check_file_sweep,
    check_repo_consistency,
    check_file_index,
    check_venv,
    check_hooks,
    check_rule_index,
    check_hook_events,
    check_tab_project,
    check_agy_tab_anchor,
    check_local_ci,
    check_db_integrity,
    check_git_identity,
    check_branch_mapping,
    check_active_project,
    check_config_branches,
    check_generation_record,
    check_project_manifest,
    check_brain_python,
    check_relay_registration,
    check_generated_ignored,
    check_changeover,
    check_machine_content,
    check_statusline,
    check_memory_tree,
    check_project_repos,
    check_project_db_git,
    check_master_develop_only,
    check_pixelbrowse,
    check_agy_statusline,
    check_agy_hooks,
    check_agy_config,
    check_hermes,
]


def run_checks(root: Path = REPO_ROOT, skip=()) -> list:
    """Every check in CHECKS but those in `skip` (check functions): the Stop hook
    doctor_stop.py leaves out check_local_ci, the one check that calls the network."""
    results = []
    for check in CHECKS:
        if check in skip:
            continue
        try:
            found = check(root)
            results.extend(found if isinstance(found, list) else [found])   # a check may give one result per file
        except Exception as e:  # a crashing check is itself a finding, never a silent skip
            results.append(_result(check.__name__.replace("check_", ""), FAIL,
                                   f"check crashed ({type(e).__name__}: {e})", "report this as a doctor bug"))
    return results


LABELS = {OK: "[ OK ]", WARN: "[WARN]", FAIL: "[FAIL]", INFO: "[INFO]"}


def main() -> int:
    parser = argparse.ArgumentParser(description="simplex_mind health checks")
    parser.add_argument("--status", action="store_true", help="compact status page, always exit 0")
    parser.add_argument("--json", action="store_true", help="machine-readable output")
    parser.add_argument("--root", type=Path, default=REPO_ROOT, help=argparse.SUPPRESS)
    args = parser.parse_args()

    results = run_checks(args.root)
    fails = [r for r in results if r["level"] == FAIL]
    warns = [r for r in results if r["level"] == WARN]

    if args.json:
        print(json.dumps({"healthy": not fails, "results": results}, indent=2))
        return 0 if args.status or not fails else 1

    if args.status:
        print(f"simplex_mind status — {len(results)} subsystems, "
              f"{len(fails)} failed, {len(warns)} warnings")
        for r in results:
            print(f"  {r['name']}: {r['level'].upper()} — {r['detail']}")
        return 0

    print(f"simplex_mind doctor — {len(results)} checks")
    for r in results:
        print(f"{LABELS[r['level']]} {r['name']}: {r['detail']}")
        if r["remedy"] and r["level"] != OK:
            print(f"       -> {r['remedy']}")
    if fails:
        print(f"\nRESULT: DEGRADED — {len(fails)} check(s) failed, {len(warns)} warning(s)")
        return 1
    if warns:
        print(f"\nRESULT: HEALTHY with {len(warns)} warning(s)")
    else:
        print("\nRESULT: HEALTHY")
    return 0


if __name__ == "__main__":
    sys.exit(main())
