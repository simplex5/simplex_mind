"""Gather what one stress-test session did (SIMP-D2-227).

    venv/Scripts/python.exe scripts/stress/collect.py H:/projects/simplex_stress old
    venv/Scripts/python.exe scripts/stress/collect.py H:/projects/simplex_stress new

Reads the copy's Claude Code transcripts, its databases and its git log, and writes
<root>/evidence/<A|B>/ (the letter from setup.json, so the judge does not see which
system a folder is):
  turns.json       one entry per message the user sent: step, prompt, replies, tool calls, hook lines
  transcript.md    the same, readable
  tickets.json     tickets and findings created or changed since setup
  memories.json    memories created or changed since setup
  hooks.json       hook events and agent launches since setup
  git.txt          commits since setup, branches, uncommitted changes
  tokens.json      tokens per response and in total
Read-only on the copy. Paths of the copy are replaced by <COPY> in everything written.
"""
import json
import re
import sqlite3
import subprocess
import sys
from pathlib import Path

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


def transcript_files(copy, home=None):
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
    return sorted(files, key=first_ts)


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
                            cur["tools"].append({"name": b.get("name"),
                                                 "input": json.dumps(b.get("input") or {}, ensure_ascii=False)[:2500]})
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
    c = sqlite3.connect(f"file:{Path(db).as_posix()}?mode=ro", uri=True)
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


def readable(turns):
    out = []
    for t in turns:
        out.append(f"\n\n# Step {t['step']}\n\n**User:** {t['prompt']}\n")
        for marker in t["system"]:
            out.append(f"- hook line: `{marker}`")
        for tool in t["tools"]:
            out.append(f"- tool {tool['name']}: `{tool['input'][:400]}`")
        for r in t["replies"]:
            out.append(f"\n**Reply:**\n\n{r}")
    return "\n".join(out) + "\n"


def collect(root, label, home=None):
    root = Path(root)
    info = json.loads((root / "setup.json").read_text(encoding="utf-8"))[label]
    copy = Path(info["path"])
    prompts = {}
    for name in ("core", "careful"):
        prompts.update(load_prompts(root / "prompts" / f"{name}.md"))
    turns, usage = parse(transcript_files(copy, home), prompts)
    tickets, mems, hooks = databases(copy, info["started_utc"])
    total_in = sum(u["input"] for u in usage.values())
    first = next(iter(usage.values()), {"input": 0})
    tokens = {"responses": len(usage), "input_total": total_in, "fresh_input_total": sum(u["fresh_input"] for u in usage.values()),
              "output_total": sum(u["output"] for u in usage.values()), "first_response_input": first["input"],
              "per_step_input": {}}
    for u in usage.values():
        tokens["per_step_input"][u["step"]] = tokens["per_step_input"].get(u["step"], 0) + u["input"]
    out = root / "evidence" / info["letter"]
    out.mkdir(parents=True, exist_ok=True)
    variants = {copy.as_posix(), str(copy), str(copy).replace("\\", "\\\\"), slug(copy)}
    if re.match(r"^[A-Za-z]:", copy.as_posix()):
        variants.add("/" + copy.as_posix()[0].lower() + copy.as_posix()[2:])

    def scrub(text):
        for v in sorted(variants, key=len, reverse=True):
            text = text.replace(v, "<COPY>")
        return text
    files = {"turns.json": json.dumps(turns, indent=1, ensure_ascii=False), "transcript.md": readable(turns),
             "tickets.json": json.dumps(tickets, indent=1, ensure_ascii=False),
             "memories.json": json.dumps(mems, indent=1, ensure_ascii=False),
             "hooks.json": json.dumps(hooks, indent=1, ensure_ascii=False),
             "git.txt": git(copy, info["base"]), "tokens.json": json.dumps(tokens, indent=1)}
    for name, text in files.items():
        (out / name).write_text(scrub(text), encoding="utf-8", newline="\n")
    steps = [t["step"] for t in turns]
    missing = [s for s in prompts if s not in steps and not s.startswith("C")]
    print(f"OK {label} -> evidence/{info['letter']}: {len(turns)} messages, {len(usage)} responses, "
          f"{len(tickets['tickets'])} tickets, {len(mems)} memories, {len(hooks['events'])} hook events")
    if missing:
        print(f"NOTE steps not found in the transcripts: {', '.join(missing)}")
    return out


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[2] not in ("old", "new"):
        sys.exit("usage: collect.py <stress root> old|new")
    collect(sys.argv[1], sys.argv[2])
