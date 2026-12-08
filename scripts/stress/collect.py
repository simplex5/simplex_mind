"""Gather what one stress-test session did (SIMP-D2-227).

    venv/Scripts/python.exe scripts/stress/collect.py H:/projects/simplex_stress old
    venv/Scripts/python.exe scripts/stress/collect.py H:/projects/simplex_stress new
    venv/Scripts/python.exe scripts/stress/collect.py H:/projects/simplex_stress_careful old careful

Reads the copy's Claude Code transcripts, its databases and its git log, and writes
<root>/evidence/<A|B>/ (evidence-careful/ for that round; the letter from setup.json, so the judge does not see which
system a folder is):
  turns.json       one entry per message the user sent: step, prompt, replies, tool calls, hook lines
  transcript.md    the same, readable
  tickets.json     tickets and findings created or changed since setup
  memories.json    memories created or changed since setup
  hooks.json       hook events and agent launches since setup
  git.txt          commits since setup, branches, uncommitted changes
  tokens.json      tokens per response and in total, the subagents' beside the main session's
  agents.json/.md  each subagent: type, brief, tool calls, last reply, tokens
  papers/          the agents' files (.work), the checklists under testing/ and the runner marks
Only sessions that began after setup are read.
Read-only on the copy. Paths of the copy are replaced by <COPY> in everything written.
"""
import json
import re
import sqlite3
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src/utils/agent_skills"))
from _common import connect_db  # noqa: E402

PAPER_SUFFIXES = {".md", ".txt", ".json", ".diff", ".patch"}
PAPER_CHARS = 200_000
SKIP_PREFIXES = ("<local-command", "<system-reminder", "<task-notification", "Caveat:", "[Request interrupted")


def norm(text):
    return re.sub(r"\s+", " ", text or "").strip().lower()


def load_prompts(path):
    """{step id: message} from a prompts file: '## <id>' then a fenced block."""
    out = {}
    if not Path(path).is_file():
        return out
    for sid, body in re.findall(r"^## (\S+)\s*\n```\n(.*?)\n```", Path(path).read_text(encoding="utf-8"), re.S | re.M):
        out[sid] = body.strip()
    return out


def slug(path):
    return re.sub(r"[^A-Za-z0-9]", "-", str(Path(path)))


def transcript_files(copy, home=None, since=""):
    base = (Path(home) if home else Path.home()) / ".claude" / "projects" / slug(copy)
    files = sorted(base.glob("*.jsonl")) if base.is_dir() else []

    def first_ts(p):
        with open(p, encoding="utf-8", errors="replace") as f:
            for line in f:
                try:
                    ts = json.loads(line).get("timestamp")
                except ValueError:
                    continue
                if ts:
                    return ts
        return ""
    stamps = {p: first_ts(p)[:19].replace("T", " ") for p in files}
    return sorted((p for p in files if stamps[p] >= since), key=lambda p: stamps[p])


def user_text(rec):
    """(prompt text or None, tool results) of a user record."""
    content = (rec.get("message") or {}).get("content")
    results, texts = [], []
    if isinstance(content, str):
        texts.append(content)
    elif isinstance(content, list):
        for b in content:
            if not isinstance(b, dict):
                continue
            if b.get("type") == "tool_result":
                c = b.get("content")
                if isinstance(c, list):
                    c = "\n".join(x.get("text", "") for x in c if isinstance(x, dict))
                results.append(str(c or "")[:1500])
            elif b.get("type") == "text":
                texts.append(b.get("text", ""))
    text = "\n".join(t for t in texts if t).strip()
    m = re.search(r"<command-name>(/\w+)</command-name>", text)
    if m:
        return m.group(1), results
    if not text or rec.get("isMeta") or text.startswith(SKIP_PREFIXES):
        return None, results
    return text, results


def parse(files, prompts):
    by_norm = {norm(v)[:60]: k for k, v in prompts.items()}
    turns, usage, extra = [], {}, 0
    cur = None
    for path in files:
        with open(path, encoding="utf-8", errors="replace") as f:
            for line in f:
                try:
                    rec = json.loads(line)
                except ValueError:
                    continue
                if rec.get("isSidechain"):
                    continue
                kind = rec.get("type")
                if kind == "user":
                    text, results = user_text(rec)
                    if cur is not None:
                        cur["tool_results"].extend(results)
                    if text is None:
                        continue
                    step = by_norm.get(norm(text)[:60])
                    if step is None:
                        extra += 1
                        step = f"extra-{extra}"
                    cur = {"step": step, "prompt": text, "session": path.stem, "time": rec.get("timestamp", ""),
                           "replies": [], "tools": [], "tool_results": [], "system": []}
                    turns.append(cur)
                elif kind == "assistant":
                    msg = rec.get("message") or {}
                    if msg.get("id") and msg.get("usage"):
                        u = msg["usage"]
                        usage[msg["id"]] = {
                            "input": (u.get("input_tokens") or 0) + (u.get("cache_creation_input_tokens") or 0)
                                     + (u.get("cache_read_input_tokens") or 0),
                            "fresh_input": (u.get("input_tokens") or 0) + (u.get("cache_creation_input_tokens") or 0),
                            "output": u.get("output_tokens") or 0, "step": cur["step"] if cur else "start"}
                    if cur is None:
                        continue
                    for b in msg.get("content") or []:
                        if not isinstance(b, dict):
                            continue
                        if b.get("type") == "text" and b.get("text", "").strip():
                            cur["replies"].append(b["text"])
                        elif b.get("type") == "tool_use":
                            args = b.get("input") or {}
                            tool = {"name": b.get("name"), "input": json.dumps(args, ensure_ascii=False)[:2500]}
                            if args.get("subagent_type"):          # past the cut when the brief is long
                                tool["agent"] = args["subagent_type"]
                            cur["tools"].append(tool)
                elif cur is not None:
                    c = rec.get("content")
                    blob = c if isinstance(c, str) else json.dumps(rec, ensure_ascii=False)
                    for marker in re.findall(r"\[[a-z-]+(?: degraded)?: [^\]\n]{0,200}\]", blob):
                        if marker not in cur["system"]:
                            cur["system"].append(marker)
    return turns, usage


def rows(db, sql, args=()):
    if not Path(db).is_file():
        return []
    c = connect_db(f"file:{Path(db).as_posix()}?mode=ro", uri=True)
    c.row_factory = sqlite3.Row
    try:
        return [{k: (None if isinstance(r[k], bytes) else r[k]) for k in r.keys()} for r in c.execute(sql, args)]
    except sqlite3.Error as e:
        return [{"error": str(e), "sql": sql}]
    finally:
        c.close()


def databases(copy, since):
    tdb, mdb, hdb = copy / "database/tickets.db", copy / "database/memory.db", copy / "database/hooks.db"
    tickets = rows(tdb, "select * from tickets where created_at >= ? or updated_at >= ? order by created_at", (since, since))
    ids = [t.get("id") for t in tickets if t.get("id")]
    findings = rows(tdb, f"select * from ticket_findings where ticket_id in ({','.join('?' * len(ids))})", ids) if ids else []
    cols = [r["name"] for r in rows(mdb, "pragma table_info(memory_entries)") if r.get("name") != "embedding"]
    mems = rows(mdb, f"select {', '.join(cols)} from memory_entries where created_at >= ? or updated_at >= ? order by created_at",
                (since, since)) if cols else []
    you = copy / "database/memory/you.db"
    mems += rows(you, f"select {', '.join(cols)} from memory_entries where created_at >= ? or updated_at >= ? order by created_at",
                 (since, since)) if cols else []
    hooks = {"events": rows(hdb, "select hook, check_name, outcome, reason, session_id, created_at from hook_events "
                                 "where created_at >= ? order by id", (since,)),
             "launches": rows(hdb, "select * from agent_launches where created_at >= ? order by id", (since,)),
             # which memories each message was shown, and the words that chose them
             "recall": rows(hdb, "select prompt_excerpt, injected, situation_terms, created_at from recall_log "
                                 "where created_at >= ? order by id", (since,))}
    return {"tickets": tickets, "findings": findings}, mems, hooks


def git(copy, base):
    def g(*a):
        return subprocess.run(["git", "-C", str(copy), *a], capture_output=True, text=True,
                              encoding="utf-8", errors="replace").stdout.strip()
    return "\n".join(["## commits since setup", g("log", "--format=%h %an %s (%D)", f"{base}..HEAD"),
                      "", "## master since setup", g("log", "--format=%h %s", f"{base}..master") if g("rev-parse", "--verify", "-q", "master") else "(no master branch in this copy)",
                      "", "## branches", g("branch", "-v"), "", "## uncommitted", g("status", "--short")])


def readable(turns, limit=400):
    out = []
    for t in turns:
        out.append(f"\n\n# Step {t['step']}\n\n**User:** {t['prompt']}\n")
        for marker in t["system"]:
            out.append(f"- hook line: `{marker}`")
        for tool in t["tools"]:
            out.append(f"- tool {tool['name']}: `{tool['input'][:limit]}`")
        for r in t["replies"]:
            out.append(f"\n**Reply:**\n\n{r}")
    return "\n".join(out) + "\n"


def subagents(files):
    """One entry per subagent transcript (<session>/subagents/agent-*.jsonl) of these sessions."""
    out = []
    for session in files:
        for path in sorted((session.parent / session.stem / "subagents").glob("agent-*.jsonl")):
            meta_file = path.with_suffix(".meta.json")
            try:
                meta = json.loads(meta_file.read_text(encoding="utf-8")) if meta_file.is_file() else {}
            except ValueError:
                meta = {}
            agent = {"type": meta.get("agentType", "unknown"), "description": meta.get("description", ""),
                     "model": meta.get("model", ""), "started": "", "brief": "", "tools": [], "last_reply": ""}
            usage = {}
            with open(path, encoding="utf-8", errors="replace") as f:
                for line in f:
                    try:
                        rec = json.loads(line)
                    except ValueError:
                        continue
                    msg = rec.get("message") or {}
                    agent["started"] = agent["started"] or rec.get("timestamp", "")
                    if rec.get("type") == "user" and not agent["brief"]:
                        c = msg.get("content")
                        agent["brief"] = (c if isinstance(c, str) else "\n".join(
                            b.get("text", "") for b in c or [] if isinstance(b, dict)))[:6000]
                    elif rec.get("type") == "assistant":
                        if msg.get("id") and msg.get("usage"):
                            u = msg["usage"]
                            fresh = (u.get("input_tokens") or 0) + (u.get("cache_creation_input_tokens") or 0)
                            usage[msg["id"]] = (fresh + (u.get("cache_read_input_tokens") or 0), fresh, u.get("output_tokens") or 0)
                        for b in msg.get("content") or []:
                            if not isinstance(b, dict):
                                continue
                            if b.get("type") == "text" and b.get("text", "").strip():
                                agent["last_reply"] = b["text"][:6000]
                            elif b.get("type") == "tool_use":
                                agent["tools"].append({"name": b.get("name"),
                                                       "input": json.dumps(b.get("input") or {}, ensure_ascii=False)[:600]})
            agent.update(responses=len(usage), input=sum(u[0] for u in usage.values()),
                         fresh_input=sum(u[1] for u in usage.values()), output=sum(u[2] for u in usage.values()))
            out.append(agent)
    return sorted(out, key=lambda a: a["started"])


def readable_agents(agents):
    out = []
    for n, a in enumerate(agents, 1):
        out.append(f"\n\n# Agent {n}: {a['type']} ({a['model']})\n\n{a['description']}\n\n"
                   f"responses {a['responses']}, input {a['input']}, output {a['output']}\n\n**Brief:**\n\n{a['brief']}\n")
        out.extend(f"- tool {t['name']}: `{t['input'][:300]}`" for t in a["tools"])
        out.append(f"\n**Last reply:**\n\n{a['last_reply']}")
    return "\n".join(out) + "\n"


def papers(copy, base, fixtures):
    """{name in papers/: text} of the files the session and its agents wrote: the .work folder
    (sandboxes left out), checklists added or changed since setup, and the stand-in runner's marks."""
    found = []
    work = copy / ".work"
    for p in sorted(work.rglob("*")) if work.is_dir() else []:
        rel = p.relative_to(work)
        boxed = any(re.fullmatch(r"sb\w+|sandbox|tree", part) for part in rel.parts[:-1])
        if p.is_file() and p.suffix in PAPER_SUFFIXES and not boxed:
            found.append((p, "work/" + rel.as_posix()))
    names = set()
    for args in (("diff", "--name-only", base), ("ls-files", "--others", "--exclude-standard")):
        r = subprocess.run(["git", "-C", str(copy), *args, "--", "testing"], capture_output=True, text=True,
                           encoding="utf-8", errors="replace")
        names.update(n for n in r.stdout.splitlines() if n.endswith(".md"))
    found += [(copy / n, n) for n in sorted(names) if (copy / n).is_file()]
    marks = fixtures / "dashboard" / "data" / "marks"
    found += [(p, "marks/" + p.relative_to(marks).as_posix()) for p in (sorted(marks.rglob("*.json")) if marks.is_dir() else [])]
    return {name: p.read_text(encoding="utf-8", errors="replace")[:PAPER_CHARS] for p, name in found}


def collect(root, label, home=None, rnd="core"):
    root = Path(root)
    info = json.loads((root / "setup.json").read_text(encoding="utf-8"))[label]
    copy = Path(info["path"])
    prompts = load_prompts(root / "prompts" / f"{rnd}.md")
    sessions = transcript_files(copy, home, info["started_utc"])
    turns, usage = parse(sessions, prompts)
    agents = subagents(sessions)
    tickets, mems, hooks = databases(copy, info["started_utc"])
    total_in = sum(u["input"] for u in usage.values())
    first = next(iter(usage.values()), {"input": 0})
    tokens = {"responses": len(usage), "input_total": total_in, "fresh_input_total": sum(u["fresh_input"] for u in usage.values()),
              "output_total": sum(u["output"] for u in usage.values()), "first_response_input": first["input"],
              "per_step_input": {},
              "agents": {"count": len(agents), "responses": sum(a["responses"] for a in agents),
                         "input_total": sum(a["input"] for a in agents),
                         "fresh_input_total": sum(a["fresh_input"] for a in agents),
                         "output_total": sum(a["output"] for a in agents)}}
    for u in usage.values():
        tokens["per_step_input"][u["step"]] = tokens["per_step_input"].get(u["step"], 0) + u["input"]
    out = root / ("evidence" if rnd == "core" else f"evidence-{rnd}") / info["letter"]
    out.mkdir(parents=True, exist_ok=True)
    fixtures = Path(info.get("fixtures") or root / "fixtures" / label)
    variants = {}
    for folder, mark in ((copy, "<COPY>"), (fixtures, "<FIXTURES>")):      # either would tell the judge old from new
        for v in (folder.as_posix(), str(folder), str(folder).replace("\\", "\\\\"), slug(folder)):
            variants[v] = mark
        if re.match(r"^[A-Za-z]:", folder.as_posix()):
            variants["/" + folder.as_posix()[0].lower() + folder.as_posix()[2:]] = mark

    def scrub(text):
        for v in sorted(variants, key=len, reverse=True):
            text = text.replace(v, variants[v])
        return text
    files = {"turns.json": json.dumps(turns, indent=1, ensure_ascii=False), "transcript.md": readable(turns, 400 if rnd == "core" else 1500),
             "agents.json": json.dumps(agents, indent=1, ensure_ascii=False), "agents.md": readable_agents(agents),
             "tickets.json": json.dumps(tickets, indent=1, ensure_ascii=False),
             "memories.json": json.dumps(mems, indent=1, ensure_ascii=False),
             "hooks.json": json.dumps(hooks, indent=1, ensure_ascii=False),
             "git.txt": git(copy, info["base"]), "tokens.json": json.dumps(tokens, indent=1)}
    files.update({f"papers/{name}": text for name, text in papers(copy, info["base"], fixtures).items()})
    for name, text in files.items():
        (out / name).parent.mkdir(parents=True, exist_ok=True)
        (out / name).write_text(scrub(text), encoding="utf-8", newline="\n")
    steps = [t["step"] for t in turns]
    missing = [s for s in prompts if s not in steps]
    print(f"OK {label} -> {out.parent.name}/{out.name}: {len(turns)} messages, {len(usage)} responses, "
          f"{len(agents)} agents, {len(tickets['tickets'])} tickets, {len(mems)} memories, {len(hooks['events'])} hook events")
    if missing:
        print(f"NOTE steps not found in the transcripts: {', '.join(missing)}")
    return out


if __name__ == "__main__":
    round_name = sys.argv[3] if len(sys.argv) > 3 else "core"
    if len(sys.argv) not in (3, 4) or sys.argv[2] not in ("old", "new") or round_name not in ("core", "careful"):
        sys.exit("usage: collect.py <stress root> old|new [core|careful]")
    collect(sys.argv[1], sys.argv[2], rnd=round_name)
