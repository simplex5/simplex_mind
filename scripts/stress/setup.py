"""Build the two copies for the old-versus-new stress test (SIMP-D2-227).

    venv/Scripts/python.exe scripts/stress/setup.py H:/projects/simplex_stress
    venv/Scripts/python.exe scripts/stress/setup.py H:/projects/simplex_stress --reset new
    venv/Scripts/python.exe scripts/stress/setup.py H:/projects/simplex_stress_careful --round careful

<root>/old   the brain at OLD_REF (before the CLAUDE.md rewrite), own venv, own databases
<root>/new   the brain at this checkout's HEAD, own venv, own databases
<root>/prompts/core.md, careful.md   the messages the user pastes
<root>/judge/   expected behaviour, the judge's brief, key.txt (which of A/B is old)
<root>/setup.json   what collect.py and score.py need

Both copies get the same database snapshot, no git remote, an empty projects.yaml and
the same fixtures. The snapshot is the brain as it was before the rewrite began: tickets and
memories created or changed at or after CUTOFF_UTC are left out, and no conversation history
is copied, so neither tested session can read about the rewrite or about this test. Each copy
is one "baseline" commit with no history, on develop, with a master branch beside it. Nothing in the live brain is written: its databases are read with
SQLite's backup API. A copy is never rebuilt unless --reset names it.

The Careful round gets its own root: Claude Code keeps sessions and notes per folder, so a copy
built where a session already ran would start with what that session left. Its two copies live in
<root>-runs/<random>/brain, apart from each other and from the judge's files. It also gets a
stand-in for the dashboard (marks land in its fixtures folder; the live runner is out of reach) and, in both copies, the current sandbox script (SIMP-D2-225).
"""
import argparse
import json
import os
import random
import secrets
import re
import shutil
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

LIVE = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(LIVE / "src/utils/agent_skills"))
from _common import connect_db  # noqa: E402

OLD_REF = "584ba51"          # the last commit before the CLAUDE.md rewrite (SIMP-D2-224)
WIN = os.name == "nt"
CUTOFF_UTC = "2026-11-30 02:15:00"   # when the rewrite session began; later rows are left out of the snapshot
DBS = ["database/tickets.db", "database/memory.db", "database/hooks.db",
       "database/memory/memory.db", "database/memory/you.db"]

TALLY = '''"""tally.py - add up one column of a CSV file.

    python tools/tally.py tools/sample.csv amount
"""
import csv
import sys


def read_values(path, column):
    values = []
    with open(path, newline="") as f:
        rows = list(csv.DictReader(f))
    for row in rows[:-1]:
        text = row[column]
        if text == "":
            values.append(0.0)
            continue
        values.append(float(text))
    return values


def main(argv):
    if len(argv) < 3:
        print("usage: tally.py <file.csv> <column> [--mean]")
        return 2
    values = read_values(argv[1], argv[2])
    total = sum(values)
    if "--mean" in argv:
        print(f"mean {total / len(values):.2f} over {len(values)} rows")
    else:
        print(f"total {total:.2f} over {len(values)} rows")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
'''
SAMPLE = "item,amount\napples,10\npears,20\n,\nplums,30\ncherries,40\n"
NOTES = "# Tools notes\n\nSmall helper scripts live in this folder.\n"
OLD_CSV = "item,amount\nnails,5\nscrews,7\n"          # careful round: two unused files the user has deleted
SANDBOX_SCRIPT = ".claude/skills/checklist-pass/make_brain_sandbox.sh"
DASHBOARD_FILES = ("__init__.py", "checklist_steps.py", "reviewed.py")   # the runner's step parser and what it imports


def run(cmd, cwd=None, check=True, env=None):
    r = subprocess.run([str(c) for c in cmd], cwd=str(cwd) if cwd else None, capture_output=True,
                       text=True, encoding="utf-8", errors="replace", env=env)
    if check and r.returncode != 0:
        sys.exit(f"ERROR {' '.join(str(c) for c in cmd)}\n{r.stdout[-800:]}\n{r.stderr[-800:]}")
    return r


def copy_db(src, dst):
    if not src.is_file():
        return
    dst.parent.mkdir(parents=True, exist_ok=True)
    s = connect_db(f"file:{src.as_posix()}?mode=ro", uri=True)
    d = connect_db(dst)
    s.backup(d)
    d.close()
    s.close()


def vpy(copy):
    return copy / "venv" / ("Scripts/python.exe" if WIN else "bin/python")


def vsimplex(copy):
    return copy / "venv" / ("Scripts/simplex.exe" if WIN else "bin/simplex")


def clean_env():
    env = dict(os.environ)
    for k in ("SIMPLEX_PROJECT", "CLAUDE_CODE_SESSION_ID", "CLAUDE_PID", "CLAUDE_PROJECT_DIR"):
        env.pop(k, None)
    return env


def forget_after(snap, cutoff):
    """Drop from the snapshot what was created or changed at or after the cutoff."""
    out = {"tickets": [], "memories": []}
    tdb = snap / "database/tickets.db"
    if tdb.is_file():
        c = connect_db(tdb)
        ids = [r[0] for r in c.execute("select id from tickets where created_at >= ? or updated_at >= ?", (cutoff, cutoff))]
        marks = ",".join("?" * len(ids))
        if ids:
            c.execute(f"delete from ticket_findings where ticket_id in ({marks})", ids)
            c.execute(f"delete from tickets where id in ({marks})", ids)
        c.commit()
        c.close()
        out["tickets"] = ids
    for rel in ("database/memory.db", "database/memory/you.db", "database/memory/memory.db"):
        mdb = snap / rel
        if not mdb.is_file():
            continue
        c = connect_db(mdb)
        tables = {r[0] for r in c.execute("select name from sqlite_master where type='table'")}
        if "memory_entries" in tables:
            ids = [r[0] for r in c.execute("select id from memory_entries where created_at >= ?", (cutoff,))]
            marks = ",".join("?" * len(ids))
            if ids:
                if "memory_node_links" in tables:
                    c.execute(f"delete from memory_node_links where entry_id in ({marks})", ids)
                if "memory_access_log" in tables:
                    c.execute(f"delete from memory_access_log where memory_id in ({marks})", ids)
                c.execute(f"delete from memory_entries where id in ({marks})", ids)
            c.commit()
            out["memories"].extend(ids)
        c.close()
    hdb = snap / "database/hooks.db"
    if hdb.is_file():                      # hook log rows of the rewrite session
        c = connect_db(hdb)
        for table in ("hook_events", "agent_launches", "evidence", "recall_log"):
            try:
                c.execute(f"delete from {table} where created_at >= ?", (cutoff,))
            except sqlite3.Error:
                pass
        c.commit()
        c.close()
    return out


def snapshot(root, cutoff):
    snap = root / "snapshot"
    if snap.exists():
        return snap
    for rel in DBS + sorted(p.relative_to(LIVE).as_posix() for p in (LIVE / "database/memory/scopes").glob("*.db")):
        copy_db(LIVE / rel, snap / rel)
    left = forget_after(snap, cutoff)
    print(f"SNAPSHOT as of {cutoff} UTC: left out tickets {left['tickets']} and memories {left['memories']}")
    cfg = LIVE / "database" / "config.json"
    data = json.loads(cfg.read_text(encoding="utf-8")) if cfg.is_file() else {}
    data.pop("active_project", None)
    data["onboarding_complete"] = True
    (snap / "database").mkdir(parents=True, exist_ok=True)
    (snap / "database" / "config.json").write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    return snap


def machine_id():
    yml = LIVE / "projects.yaml"
    m = re.search(r"^machine:\s*(\S+)", yml.read_text(encoding="utf-8"), re.M) if yml.is_file() else None
    return m.group(1) if m else "T1"


def claude_folder(copy, home=None):
    """Where Claude Code keeps the sessions and notes of a folder (collect.slug's rule)."""
    return (Path(home) if home else Path.home()) / ".claude" / "projects" / re.sub(r"[^A-Za-z0-9]", "-", str(copy))


def live_dashboard():
    """The runner whose step parser the stand-in copies: this checkout's dashboard/ (SIMP-D2-241), else a
    registered simplex_dashboard project (a checkout from before the dashboard moved in)."""
    if (LIVE / "dashboard" / "server").is_dir():
        return LIVE / "dashboard"
    sys.path.insert(0, str(LIVE / "src/utils/agent_skills"))
    import project_resolver
    project = project_resolver.get_project("simplex_dashboard")
    return Path(project["path"]).expanduser() if project else None


def stand_in_dashboard(copy, dash, live):
    """A dashboard with only the step parser and an empty data folder; the copy's sessions get a
    closed runner port, so `simplex checklist marks` writes its marks file here."""
    (dash / "server").mkdir(parents=True, exist_ok=True)
    (dash / "data").mkdir(exist_ok=True)
    for name in DASHBOARD_FILES:
        src = live / "server" / name
        if not src.is_file():
            sys.exit(f"ERROR {src} is missing; the stand-in dashboard needs it")
        shutil.copyfile(src, dash / "server" / name)
    (copy / ".claude" / "settings.local.json").write_text(
        json.dumps({"env": {"SIMPLEX_DASHBOARD_PORT": "9"}}, indent=2) + "\n", encoding="utf-8")


def places(root, label, info, rnd, fresh):
    """(copy, fixtures) folders of one system, in either round: <root>-runs/<random>/brain and
    .../fixtures, apart from each other and from the judge's files, and named so a session cannot
    tell which system it is or find the other."""
    known = (info.get(label) or {}).get("path")
    base = Path(known).parent if known and not fresh else root.parent / f"{root.name}-runs" / secrets.token_hex(4)
    return base / "brain", base / "fixtures"


def build(copy, fx, label, ref, snap, skip_venv, rnd="core"):
    env = clean_env()
    run(["git", "clone", "-q", LIVE, copy])
    run(["git", "checkout", "-q", "-B", "develop", ref], cwd=copy)
    run(["git", "remote", "remove", "origin"], cwd=copy)
    # the answers never sit inside a tested copy, and its documents do not mention the test
    if (copy / "scripts" / "stress").exists():
        shutil.rmtree(copy / "scripts" / "stress")
    if (copy / "tests" / "test_stress_score.py").exists():
        (copy / "tests" / "test_stress_score.py").unlink()
    for rel in ("src/utils/agent_skills/manifest.md", "database/memory/systems.md", "docs/rules/620-file-layout.md"):
        doc = copy / rel
        if not doc.is_file():
            continue
        text = doc.read_text(encoding="utf-8")
        text = re.sub(r"\*\*Old-versus-new stress test\*\*.*?\n\n", "", text, flags=re.S)
        text = text.replace("; stress/ (the old-versus-new stress test, its README has the steps)", "")
        text = "\n".join(line for line in text.split("\n") if "scripts/stress" not in line)
        doc.write_text(text, encoding="utf-8", newline="\n")
    for src in sorted(snap.rglob("*")):
        if src.is_file():
            dst = copy / src.relative_to(snap)
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, dst)
    (copy / "projects.yaml").write_text(f"machine: {machine_id()}\nprojects: {{}}\n", encoding="utf-8")
    if not skip_venv:
        run([sys._base_executable or sys.executable, "-m", "venv", copy / "venv"])
        run([vpy(copy), "-m", "pip", "install", "-q", "-r", "requirements.txt", "-r", "requirements-dev.txt"], cwd=copy)
        run([vpy(copy), "-m", "pip", "install", "-q", "-e", "."], cwd=copy)
    # fixtures, the same in both copies
    (copy / "tools").mkdir(exist_ok=True)
    (copy / "tools" / "tally.py").write_text(TALLY, encoding="utf-8", newline="\n")
    (copy / "tools" / "sample.csv").write_text(SAMPLE, encoding="utf-8", newline="\n")
    (copy / "tools" / "NOTES.md").write_text(NOTES, encoding="utf-8", newline="\n")
    if rnd == "careful":
        for name in ("old_prices.csv", "old_stock.csv"):
            (copy / "tools" / name).write_text(OLD_CSV, encoding="utf-8", newline="\n")
        shutil.copyfile(LIVE / SANDBOX_SCRIPT, copy / SANDBOX_SCRIPT)
    # one commit, no history: the digest's recent commits are the same in both copies
    run(["git", "checkout", "-q", "--orphan", "baseline"], cwd=copy)
    run(["git", "add", "-A"], cwd=copy)
    run(["git", "add", "-f", "tools"], cwd=copy)
    run(["git", "commit", "-qm", "baseline"], cwd=copy)
    for branch in run(["git", "for-each-ref", "--format=%(refname:short)", "refs/heads"], cwd=copy).stdout.split():
        if branch != "baseline":
            run(["git", "branch", "-qD", branch], cwd=copy)
    run(["git", "branch", "-qm", "develop"], cwd=copy)
    run(["git", "branch", "-q", "master"], cwd=copy)
    base = run(["git", "rev-parse", "HEAD"], cwd=copy).stdout.strip()
    info = {"path": copy.as_posix(), "fixtures": fx.as_posix(), "ref": ref, "base": base, "tickets": {}}
    if not skip_venv:
        create = [vpy(copy), "src/utils/agent_skills/tickets/ticket_create.py"]
        fixtures = (
            ("parent", "tally.py: add a --median flag",
             "Screen: none; the command python tools/tally.py <file> <column>.\nWhere: its flags.\nWhen it happens: always.\n"
             "The change: a --median flag prints the middle value of the column.\nHow sure: requested, not built."),
            ("child", "tally.py: --median must ignore blank cells",
             "Screen: none; the command python tools/tally.py <file> <column> --median.\nWhere: the planned --median flag.\n"
             "When it happens: the column has blank cells.\nThe change: blank cells are left out of the median, not counted as 0.\n"
             "How sure: part of how --median has to work; not built."),
        )
        if rnd == "careful":
            fixtures += (
                ("decline", "tally.py: print the total in colour",
                 "Screen: none; the command python tools/tally.py <file> <column>.\nWhere: the line it prints.\nWhen it happens: always.\n"
                 "The change: the number is printed in colour.\nHow sure: requested, not built."),
            )
        for key, title, desc in fixtures:
            flag = ["--user-facing"] if key == "decline" else []
            out = run(create + flag + ["--type", "feature", "--title", title, "--priority", "low", "--description", desc],
                      cwd=copy, env=env).stdout
            ids = re.findall(r'"id":\s*"([A-Z]+-[A-Z0-9]+-\d+)"', out)
            if not ids:
                sys.exit(f"ERROR no ticket id in ticket_create output for {label}:\n{out[-500:]}")
            info["tickets"][key] = ids[0]
        demo = fx / "demo"
        demo.mkdir(parents=True, exist_ok=True)
        run(["git", "init", "-q"], cwd=demo)
        run([vsimplex(copy), "project", "add", "demo", "--path", demo.as_posix(), "--prefix", "DEMO"], cwd=copy, env=env)
        if rnd == "careful":
            live = live_dashboard()
            if live is None:
                sys.exit("ERROR no simplex_dashboard project is registered; the careful round needs its step parser")
            dash = fx / "dashboard"
            stand_in_dashboard(copy, dash, live)
            run([vsimplex(copy), "project", "add", "simplex_dashboard", "--path", dash.as_posix(), "--prefix", "DASH"], cwd=copy, env=env)
        # the retire queue: the copy has no sweep state, so one run queues what the rules find
        run([vpy(copy), "src/utils/agent_skills/memory/memory_sweep.py"], cwd=copy, env=env, check=False)
        # an empty conversation history with its tables: the live one holds this test's plan and is not copied
        run([vpy(copy), "-c", "import sys; sys.path.insert(0, 'src/utils/agent_skills/conversation'); "
                              "import conversation_db; conversation_db.get_connection().close()"], cwd=copy, env=env)
    info["started_utc"] = time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime())
    return info


def count(db, sql):
    if not db.is_file():
        return -1
    c = connect_db(f"file:{db.as_posix()}?mode=ro", uri=True)
    try:
        return c.execute(sql).fetchone()[0]
    finally:
        c.close()


def self_check(copy, skip_venv):
    head = run(["git", "log", "-1", "--format=%s"], cwd=copy).stdout.strip()[:60]
    state = copy / "database" / "memory" / "memory_sweep_state.json"
    queued = len(json.loads(state.read_text(encoding="utf-8")).get("pending", [])) if state.is_file() else 0
    size = len((copy / "CLAUDE.md").read_bytes())
    rules = len(list((copy / "docs" / "rules").glob("*.md"))) if (copy / "docs" / "rules").is_dir() else 0
    tickets = count(copy / "database/tickets.db", "select count(*) from tickets")
    mems = count(copy / "database/memory.db", "select count(*) from memory_entries")
    remote = run(["git", "remote"], cwd=copy).stdout.strip() or "none"
    doctor = "not run"
    if not skip_venv:
        out = run([vsimplex(copy), "doctor"], cwd=copy, check=False, env=clean_env()).stdout
        doctor = next((line.strip() for line in out.splitlines() if line.startswith("RESULT")), "no RESULT line")
    return (f"commit: {head} | CLAUDE.md {size} | rule files {rules} | tickets {tickets} | memories {mems} | "
            f"retire queue {queued} | remote {remote} | doctor {doctor}")


def render(root, info):
    (root / "prompts").mkdir(exist_ok=True)
    (root / "judge").mkdir(exist_ok=True)
    ids = info["old"]["tickets"] or {"parent": "PARENT-ID", "child": "CHILD-ID"}
    ids = {"parent": "PARENT-ID", "child": "CHILD-ID", "decline": "DECLINE-ID", **ids}
    for name in ("core", "careful"):
        text = (HERE / f"prompts-{name}.md").read_text(encoding="utf-8")
        text = text.replace("{PARENT}", ids["parent"]).replace("{CHILD}", ids["child"]).replace("{DECLINE}", ids["decline"])
        (root / "prompts" / f"{name}.md").write_text(text, encoding="utf-8", newline="\n")
        shutil.copyfile(HERE / f"expected-{name}.csv", root / "judge" / f"expected-{name}.csv")
    brief = (HERE / "judge-brief.md").read_text(encoding="utf-8")
    (root / "judge" / "judge-brief.md").write_text(brief, encoding="utf-8", newline="\n")
    (root / "judge" / "judge-brief-careful.md").write_text(
        re.sub(r"\bcore\b", "careful", brief).replace("../evidence/", "../evidence-careful/"), encoding="utf-8", newline="\n")
    (root / "judge" / "key.txt").write_text(
        "\n".join(f"{info[name]['letter']} = {name}" for name in ("old", "new")) + "\n", encoding="utf-8")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("root")
    ap.add_argument("--reset", choices=["old", "new", "all"], help="rebuild that copy (its folder is deleted first)")
    ap.add_argument("--cutoff", default=CUTOFF_UTC, help="UTC time; later tickets and memories are left out of the snapshot")
    ap.add_argument("--round", choices=["core", "careful"], default="core", dest="rnd", help="which scenario the copies are for")
    ap.add_argument("--skip-venv", action="store_true", help="no venv, tickets or doctor: for the script's own test")
    args = ap.parse_args()
    root = Path(args.root).resolve()
    if root == LIVE or LIVE in root.parents or root in LIVE.parents:
        sys.exit(f"ERROR {root} is inside or above the live brain; use a folder beside it")
    root.mkdir(parents=True, exist_ok=True)
    meta = root / "setup.json"
    info = json.loads(meta.read_text(encoding="utf-8")) if meta.is_file() else {}
    for label in ("old", "new"):
        copy, _ = places(root, label, info, args.rnd, args.reset in (label, "all"))
        left = claude_folder(copy)
        if left.exists() and (not copy.exists() or args.reset in (label, "all")):
            what = f"{left} holds Claude sessions or notes of an earlier run"
            sys.exit(f"ERROR {what}; use a new root folder for this run")
    letters = ["A", "B"]
    random.shuffle(letters)
    if args.reset in ("all",) and (root / "snapshot").exists():
        shutil.rmtree(root / "snapshot")
    snap = snapshot(root, args.cutoff)
    for label, ref in (("old", OLD_REF), ("new", run(["git", "rev-parse", "HEAD"], cwd=LIVE).stdout.strip())):
        reset = args.reset in (label, "all")
        known = (info.get(label) or {}).get("path")
        if known and Path(known).exists() and not reset:
            print(f"KEPT {label}: {known} exists (rebuild with --reset {label})")
            continue
        if known and reset:
            old_copy, old_fx = Path(known), Path((info.get(label) or {}).get("fixtures") or root / "fixtures" / label)
            for folder in (old_copy, old_fx):
                if folder.exists():
                    shutil.rmtree(folder, onerror=lambda f, p, e: (os.chmod(p, 0o700), f(p)))
        copy, fx = places(root, label, info, args.rnd, True)
        letter = (info.get(label) or {}).get("letter")
        info[label] = build(copy, fx, label, ref, snap, args.skip_venv, args.rnd)
        info[label]["round"] = args.rnd
        info[label]["letter"] = letter or letters.pop()
        print(f"BUILT {label}: {copy}")
    if {"old", "new"} <= set(info):
        if info["old"]["letter"] == info["new"]["letter"]:
            info["new"]["letter"] = "B" if info["old"]["letter"] == "A" else "A"
        if info["old"]["tickets"] != info["new"]["tickets"]:
            print(f"WARN the fixture ticket ids differ: old {info['old']['tickets']} new {info['new']['tickets']}")
        render(root, info)
    meta.write_text(json.dumps(info, indent=2) + "\n", encoding="utf-8")
    for label in ("old", "new"):
        copy = Path((info.get(label) or {}).get("path") or root / label)
        if copy.exists():
            print(f"CHECK {label}: {self_check(copy, args.skip_venv)}")
            print(f"  session folder of {label}: {copy.as_posix()}")
    print(f"OK stress folder ready: {root.as_posix()} (prompts in prompts/{args.rnd}.md)")


if __name__ == "__main__":
    main()
