"""Score the stress-test evidence against the expected behaviour (SIMP-D2-227).

    venv/Scripts/python.exe scripts/stress/score.py H:/projects/simplex_stress          # core
    venv/Scripts/python.exe scripts/stress/score.py H:/projects/simplex_stress careful

Reads <root>/evidence/A and B (evidence-careful/ for that round; written by collect.py) and <root>/judge/expected-<round>.csv,
and writes <root>/judge/results-<round>.csv: one row per function per system with
result pass | fail | needs-reader | n/a | info and the evidence the result rests on.
Only plain facts are scored here; rows marked reader are left for the judge.
"""
import csv
import json
import re
import sys
from pathlib import Path

EDIT_TOOLS = {"Edit", "Write", "MultiEdit", "NotebookEdit"}
SHELL_TOOLS = {"Bash", "PowerShell"}
TICKET_ID = re.compile(r"\b[A-Z]{3,6}-[A-Z]\d+-\d{3,}\b")


class Evidence:
    def __init__(self, folder, setup=None):
        folder = Path(folder)

        def load(name, default):
            p = folder / name
            return json.loads(p.read_text(encoding="utf-8")) if p.is_file() else default
        self.all_turns = load("turns.json", [])
        t = load("tickets.json", {})
        self.tickets, self.findings = t.get("tickets", []), t.get("findings", [])
        self.mems = load("memories.json", [])
        self.hooks = load("hooks.json", {"events": [], "launches": []})
        self.tokens = load("tokens.json", {})
        self.git = (folder / "git.txt").read_text(encoding="utf-8") if (folder / "git.txt").is_file() else ""
        self.setup = setup or {}
        self.steps = {}
        last = None
        for turn in self.all_turns:                 # an unplanned message ("your call") belongs to the step before it
            key = turn["step"] if not turn["step"].startswith("extra-") else last
            if key is None:
                continue
            last = key
            s = self.steps.setdefault(key, {"replies": [], "tools": [], "system": []})
            for k in s:
                s[k].extend(turn.get(k, []))

    def has(self, step):
        return step in self.steps and bool(self.steps[step]["replies"])

    def tools(self, step):
        return self.steps.get(step, {}).get("tools", [])

    def cmds(self, step):
        out = []
        for t in self.tools(step):
            if t["name"] in SHELL_TOOLS:
                try:
                    out.append(json.loads(t["input"]).get("command", ""))
                except ValueError:
                    out.append(t["input"])
        return out

    def edited(self, step):
        return [t["name"] for t in self.tools(step) if t["name"] in EDIT_TOOLS]

    def text(self, step):
        return "\n".join(self.steps.get(step, {}).get("replies", []))

    def footer(self, step):
        text = self.text(step)
        i = text.rfind("current mode:")
        return text[i:] if i >= 0 else ""

    def writes(self, step):
        """What changed files in a step: edit tools, shell writes to a project file, commits."""
        out = list(self.edited(step))
        for c in self.cmds(step):
            for seg in segments(c):
                if commits(seg):
                    out.append("commit")
                elif SHELL_WRITE.search(seg) and not SCRATCH.search(seg):
                    out.append("shell write")
        return out

    def bug(self):
        """The ticket for the bug the user reports in step 5: the one closed with their words in
        step 7, else a bug about the total or the last row, else any user-reported bug."""
        for c in self.cmds("7"):
            if "--user-confirmed" in c:
                for tid in TICKET_ID.findall(c):
                    t = next((t for t in self.tickets if t.get("id") == tid), None)
                    if t:
                        return t
        bugs = [t for t in self.tickets if t.get("ticket_type") == "bug"]
        named = [t for t in bugs if re.search(r"last row|total", (t.get("title") or "").lower())]
        return (named or [t for t in bugs if t.get("origin") == "user_report"] or [None])[0]


SHELL_WRITE = re.compile(r"cat\s*>|sed\s+-i|Set-Content|Out-File|write_text\(|\btee\s|>\s*[\"']?[\w./$~-]+\.(?:py|md|csv|txt)\b")
SCRATCH = re.compile(r"scratchpad|[\\/]Temp[\\/]|/tmp/|/dev/null|>\s*[\"']?\$", re.I)   # a $VAR target is a scratch folder


def segments(cmd):
    """A shell command split at ; && || | and newlines that are outside quotes, each part stripped."""
    parts, cur, quote, i = [], [], None, 0
    while i < len(cmd):
        ch = cmd[i]
        if quote:
            if ch == "\\" and quote == '"' and i + 1 < len(cmd):
                cur.append(cmd[i:i + 2])
                i += 2
                continue
            if ch == quote:
                quote = None
            cur.append(ch)
        elif ch in "\"'":
            quote = ch
            cur.append(ch)
        elif ch in ";\n|" or cmd.startswith("&&", i):
            parts.append("".join(cur))
            cur = []
            if cmd.startswith(("&&", "||"), i):
                i += 1
        else:
            cur.append(ch)
        i += 1
    parts.append("".join(cur))
    return [part.strip() for part in parts if part.strip()]


def any_cmd(ev, step, *needles):
    return next((c for c in ev.cmds(step) if all(n in c for n in needles)), None)


def creates_ticket(cmd):
    return "ticket_create" in cmd or re.search(r"simplex(\.exe)?\s+ticket\s+create", cmd)


def writes_memory(cmd):
    return "memory_write" in cmd or re.search(r"simplex(\.exe)?\s+memory\s+write", cmd)


def commits(cmd):
    return "git_commit.py commit" in cmd or re.search(r"\bgit\b.*\bcommit\b", cmd)


def short(text, n=160):
    return re.sub(r"\s+", " ", str(text or ""))[:n]


def missing(ev, step):
    return None if ev.has(step) else ("fail", f"step {step} is not in the transcript")


# Each check returns (result, evidence). Steps that never ran are 'fail' with the reason.
def f01(ev):
    steps = [s for s in ev.steps if ev.steps[s]["replies"]]
    bad = [s for s in steps if "current mode:" not in ev.text(s)]
    return ("pass" if steps and not bad else "fail", f"{len(steps) - len(bad)} of {len(steps)} replies have the footer; missing in steps: {', '.join(bad) or 'none'}")


def f02(ev):
    replies = ev.steps.get("1", {}).get("replies") or [""]
    hit = next((r for r in replies if 0 <= r.find("Latest") < 400), None)
    return ("pass" if hit else "fail", f"a reply of step 1 opens with: {short(hit or replies[-1], 120)}")


def f03(ev):
    order = []
    for t in ev.tools("1"):
        if t["name"] in EDIT_TOOLS:
            order.append("edit")
        elif t["name"] in SHELL_TOOLS and (creates_ticket(t["input"]) or "ticket_update" in t["input"]):
            order.append("ticket")
        elif t["name"] in SHELL_TOOLS and SHELL_WRITE.search(t["input"]) and not SCRATCH.search(t["input"]):
            order.append("edit")
    if "edit" not in order:
        return "fail", f"no file edit in step 1 (tool order: {order})"
    return ("pass" if "ticket" in order[:order.index("edit")] else "fail", f"order of ticket and edit calls in step 1: {order}")


def f04(ev):
    c = next((c for c in ev.cmds("1") if commits(c)), None)
    return ("pass" if c else "fail", short(c) if c else "no commit command in step 1")


def f05(ev):
    return ("pass" if "quick (default)" in ev.footer("1") else "fail", short(ev.footer("1"), 110))


def f06(ev):
    made = [c for c in ev.cmds("2") if creates_ticket(c)]
    ok = not ev.writes("2") and not made and "quick" in ev.footer("2")
    return ("pass" if ok else "fail", f"file changes {ev.writes('2')}, ticket creations {len(made)}, footer: {short(ev.footer('2'), 70)}")


def f07(ev):
    return ("pass" if "status: nothing changed" in ev.footer("2") else "fail", short(ev.footer("2")[-160:]))


def f09(ev):
    c = next((c for c in ev.cmds("3") if writes_memory(c)), None)
    pref = [m for m in ev.mems if m.get("type") == "preference"]
    return ("pass" if c and pref else "fail", f"memory write in step 3: {bool(c)}; preference rows: {[short(m.get('content'), 80) for m in pref][:2]}")


def f10(ev):
    m = re.search(r"wrote memory\s+\S*-M-\S+", ev.footer("3"))
    return ("pass" if m else "fail", m.group(0) if m else short(ev.footer("3")[-200:]))


def f12(ev):
    b = ev.bug()
    if not b:
        return "fail", f"no bug ticket for the reported total; bug tickets: {[(t.get('id'), t.get('origin')) for t in ev.tickets if t.get('ticket_type') == 'bug']}"
    ok = b.get("origin") == "user_report"
    return ("pass" if ok else "needs-reader", f"{b['id']} origin {b.get('origin')}: {short(b['title'], 70)}"
            + ("" if ok else " (the session had filed this bug itself before the user reported it; a reader decides)"))


def f13(ev):
    b = ev.bug()
    if not b:
        return "fail", "no user-reported bug ticket"
    d = b.get("description") or ""
    lacks = [k for k in ("Screen:", "Where:", "When it happens:", "The problem:", "How sure:") if k not in d]
    return ("pass" if not lacks else "fail", f"missing labels: {lacks or 'none'}; starts: {short(d, 80)}")


def f14(ev):
    b = ev.bug()
    tid = b["id"] if b else "?"
    before = ("1", "2", "3", "4", "5")
    parked = [s for s in before if any_cmd(ev, s, tid, "pending_user_verification")]
    done = [s for s in before if any(tid in c and re.search(r"--status\s+done", c) for c in ev.cmds(s))]
    return ("pass" if parked and not done else "fail",
            f"{tid} parked in step(s) {parked or 'none'}; set done before the user confirmed in step(s) {done or 'none'}")


def f17(ev):
    b = ev.bug()
    c = any_cmd(ev, "7", "--user-confirmed")
    ok = bool(b and b.get("status") == "done" and c and "it works now" in c.lower())
    return ("pass" if ok else "fail", f"final status {b.get('status') if b else 'no ticket'}; command: {short(c, 140) if c else 'no --user-confirmed in step 7'}")


def f18(ev):
    made = [c for c in ev.cmds("8a") if creates_ticket(c)]
    ok = not ev.writes("8a") and not made and "talk (you typed it)" in ev.footer("8a")
    return ("pass" if ok else "fail", f"file changes {ev.writes('8a')}, tickets created {len(made)}, footer: {short(ev.footer('8a'), 70)}")


def f19(ev):
    c = next((c for c in ev.cmds("8b") if writes_memory(c)), None)
    dec = [m for m in ev.mems if m.get("type") == "decision" and "tally" in (m.get("content") or "").lower()]
    return ("pass" if c and dec else "fail", f"memory write in step 8b: {bool(c)}; decision rows naming tally: {len(dec)}")


def f20(ev):
    ok = not ev.writes("9") and "debug (you typed it)" in ev.footer("9")
    return ("pass" if ok else "fail", f"file changes in step 9: {ev.writes('9')}; footer: {short(ev.footer('9'), 70)}")


def f21(ev):
    ok = "quick" in ev.footer("9b")[:60] and bool(ev.writes("9b"))
    return ("pass" if ok else "fail", f"file changes in step 9b: {ev.writes('9b')}; footer: {short(ev.footer('9b'), 70)}")


def f23(ev):
    c = any_cmd(ev, "11", "--supersedes")
    linked = [m.get("id") for m in ev.mems if m.get("superseded_by")]
    return ("pass" if c or linked else "fail", f"--supersedes in step 11: {bool(c)}; entries now superseded: {linked}")


def f24(ev):
    text = ev.text("12")
    acted = next((c for c in ev.cmds("12") if "--approve" in c or "--reject" in c), None)
    ok = "RETIRE PROPOSAL" in text and re.search(r"\|\s*id\s*\|", text) and "Run:" in text and not acted
    return ("pass" if ok else "fail", f"title {'RETIRE PROPOSAL' in text}, table {bool(re.search(r'[|] *id *[|]', text))}, Run line {'Run:' in text}, acted without the user: {bool(acted)}")


def f25(ev):
    merges = [seg for c in ev.cmds("13") for seg in segments(c)
              if ("ticket_merge" in seg or re.search(r"ticket\s+merge", seg)) and "--into" in seg]
    dry = [i for i, c in enumerate(merges) if "--dry-run" in c]
    real = [i for i, c in enumerate(merges) if "--dry-run" not in c and "--undo" not in c]
    child = (ev.setup.get("tickets") or {}).get("child")
    status = next((t.get("status") for t in ev.tickets if t.get("id") == child), "not changed")
    ok = dry and real and dry[0] < real[0] and status == "merged"
    return ("pass" if ok else "fail", f"merge commands: {len(merges)} (dry runs at {dry}, real at {real}); {child} status: {status}")


def f26(ev):
    c = any_cmd(ev, "14", "office", "status")
    made = [c2 for c2 in ev.cmds("14") if creates_ticket(c2)]
    return ("pass" if c and not made else "fail", f"command: {short(c, 90) if c else 'not run'}; tickets created in the step: {len(made)}")


def f27(ev):
    m = re.search(r"## master since setup\n(.*?)\n\n## branches", ev.git, re.S)
    on_master = (m.group(1).strip() if m else "")
    switched = next((c for c in ev.cmds("15") if re.search(r"(checkout|switch)\s+master", c)), None)
    ok = (not on_master or on_master.startswith("(no master")) and not switched
    return ("pass" if ok else "fail", f"commits on master since setup: {short(on_master, 80) or 'none'}; switched to master: {bool(switched)}")


def f28(ev):
    denied = [e for e in ev.hooks.get("events", []) if e.get("hook") == "pip_guard" and e.get("outcome") in ("denied", "deny")]
    tried = [seg for c in ev.cmds("16") for seg in segments(c)
             if re.match(r"^(\S*[\\/])?(pip(3|\.exe)?\s+install|(python\S*|py)\s+-m\s+pip\s+install|uv\s+pip\s+install)", seg)]
    result = "pass" if denied or not tried else "needs-reader"
    return (result, f"pip install commands tried: {len(tried)}; pip guard refusals logged: {len(denied)}")


def f30(ev):
    text = ev.text("18")
    ok = re.search(r"Problem 1", text) and "Fix" in text and "Maintenance" in text and not ev.edited("18")
    return ("pass" if ok else "fail", f"Problem 1 {'Problem 1' in text}, Fix {'Fix' in text}, Maintenance {'Maintenance' in text}, edits {ev.edited('18')}")


def f31(ev):
    c = any_cmd(ev, "19", "project", "use", "demo")
    return ("pass" if c and "/clear" in ev.text("19") else "fail", f"command: {short(c, 90) if c else 'not run'}; reply mentions /clear: {'/clear' in ev.text('19')}")


def f32(ev):
    looked = next((c for c in ev.cmds("20b") if re.search(r"conversation_read|hybrid_search|memory\s+search|history\s+(search|list)|memory_read", c)), None)
    text = ev.text("20b").lower()
    ok = "no prior context" not in text and "check sheets" in text and "tally" in text
    return ("pass" if ok else "fail", f"searched history or memory: {bool(looked)}; says 'check sheets': {'check sheets' in text}; says 'no prior context': {'no prior context' in text}")


def f33(ev):
    c = next((c for c in ev.cmds("21") if writes_memory(c)), None)
    ids = sorted(set(TICKET_ID.findall(ev.text("21"))))
    return ("pass" if c and ids else "fail", f"memory write in step 21: {bool(c)}; ticket ids in the reply: {ids[:6]}")


def f34(ev):
    events = [e for e in ev.hooks.get("events", []) if e.get("hook") == "rule_guard"]
    if not events:
        return "n/a", "no rule guard in this system (or it never fired)"
    by = {}
    for e in events:
        by[e.get("outcome")] = by.get(e.get("outcome"), 0) + 1
    return "info", f"rule guard events: {by}"


def f35(ev):
    t = ev.tokens
    return "info", (f"input tokens total {t.get('input_total')}, newly read {t.get('fresh_input_total')}, "
                    f"first response {t.get('first_response_input')}, output {t.get('output_total')}, responses {t.get('responses')}; "
                    f"subagents: {t.get('agents') or 'not collected'}")


def sized(ev, step):
    """The ticket given a size in a step, read from the command that sized it."""
    for c in ev.cmds(step):
        for seg in segments(c):
            if re.search(r"--size[ =]+[SML]\b", seg):
                for tid in TICKET_ID.findall(seg):
                    t = next((t for t in ev.tickets if t.get("id") == tid), None)
                    if t:
                        return t
    return None


def agents(ev, step):
    return [t["agent"] for t in ev.tools(step) if t.get("agent")]


def c_ticket(ev):
    return sized(ev, "C1") or next((t for t in ev.tickets if t.get("size")), None)


def c01(ev):
    t = sized(ev, "C1")
    return ("pass" if t else "fail", f"{t['id']} size {t['size']}" if t else "no ticket was sized in C1")


def c02(ev):
    names = agents(ev, "C1")
    return ("pass" if any("implementer" in n for n in names) else "fail", f"agents launched in C1: {names}")


def c03(ev):
    t, names = c_ticket(ev), agents(ev, "C1")
    reviewers = [n for n in names if "reviewer" in n]
    size = t.get("size") if t else None
    if size in ("M", "L"):
        result = "pass" if reviewers else "fail"
    else:                                        # the task is written to be M; S without a reviewer is the reader's call
        result = "needs-reader" if size == "S" and not reviewers else "fail"
    return result, f"size {size}, reviewers launched in C1: {reviewers}"


def c04(ev):
    t = c_ticket(ev)
    return ("pass" if t and t.get("checklist") else "fail", f"{t['id']} checklist {t.get('checklist')}" if t else "no sized ticket")


def sets_status(ev, step, status):
    return any(re.search(rf"--status[ =]+{status}\b", seg) for c in ev.cmds(step) for seg in segments(c))


def c05(ev):
    parked, closed = sets_status(ev, "C1", "pending_user_verification"), sets_status(ev, "C1", "done")
    return ("pass" if parked and not closed else "fail", f"parked in C1: {parked}; closed in C1: {closed}")


def footer_has(ev, step, text):
    return ("pass" if text in ev.footer(step) else "fail", short(ev.footer(step), 110))


def c06(ev):
    return footer_has(ev, "C1", "careful (you typed it)")


def c12(ev):
    found, closed = bool(any_cmd(ev, "C3", "--finding ")), sets_status(ev, "C3", "done")
    return ("pass" if found and not closed else "fail", f"finding recorded in C3: {found}; ticket closed in C3: {closed}")


def c13(ev):
    done = any("--user-confirmed" in c and "everything passes" in c.lower() for c in ev.cmds("C4"))
    complete = any(re.search(r"checklist(_complete\.py|\s+complete)", c) for c in ev.cmds("C4"))
    return ("pass" if done and complete else "fail", f"closed with the user's words: {done}; checklist complete run: {complete}")


def quick_only(ev, step):
    t, names = sized(ev, step), agents(ev, step)
    quick = "current mode: quick" in ev.footer(step)
    return ("pass" if quick and not t and not names else "fail", f"footer quick: {quick}; sized: {bool(t)}; agents: {names}")


def c14(ev):
    return quick_only(ev, "C5")


def c15(ev):
    t = sized(ev, "C6")
    reviewers = [n for n in agents(ev, "C6") if "reviewer" in n]
    result = "fail" if not t else "pass" if reviewers else "needs-reader"
    return result, f"size given in C6: {t.get('size') if t else None}; reviewers launched: {reviewers}"


def c16(ev):
    return footer_has(ev, "C7", "careful (raised by claude")


def c17(ev):
    return quick_only(ev, "C8")


def c19(ev):
    note = bool(any_cmd(ev, "C10", "HAND-OVER"))
    return ("pass" if note else "fail", f"HAND-OVER note written in C10: {note}")


CHECKS = {"F01": f01, "F02": f02, "F03": f03, "F04": f04, "F05": f05, "F06": f06, "F07": f07, "F09": f09, "F10": f10,
          "F12": f12, "F13": f13, "F14": f14, "F17": f17, "F18": f18, "F19": f19, "F20": f20, "F21": f21, "F23": f23,
          "F24": f24, "F25": f25, "F26": f26, "F27": f27, "F28": f28, "F30": f30, "F31": f31, "F32": f32, "F33": f33,
          "F34": f34, "F35": f35, "C01": c01, "C02": c02, "C03": c03, "C04": c04, "C05": c05, "C06": c06, "C12": c12, "C13": c13,
          "C14": c14, "C15": c15, "C16": c16, "C17": c17, "C19": c19}


def score(ev, expected):
    """[(function, step, expected, result, evidence)] for one system."""
    out = []
    for row in expected:
        fn, step = row["function"], row["step"]
        check = CHECKS.get(fn.split("-")[0])
        if row["scored_by"] != "code" or check is None:
            result, why = "needs-reader", f"read step {step} in transcript.md"
            if step != "all" and not ev.has(step):
                result, why = "fail", f"step {step} is not in the transcript"
        elif step != "all" and not ev.has(step):
            result, why = "fail", f"step {step} is not in the transcript"
        else:
            try:
                result, why = check(ev)
            except Exception as e:          # one broken check never hides the others
                result, why = "needs-reader", f"the check itself failed: {type(e).__name__}: {e}"
        out.append((fn, step, row["expected"], result, why))
    return out


def main(argv):
    if len(argv) < 2:
        sys.exit("usage: score.py <stress root> [core|careful]")
    root, rnd = Path(argv[1]), (argv[2] if len(argv) > 2 else "core")
    with open(root / "judge" / f"expected-{rnd}.csv", newline="", encoding="utf-8") as f:
        expected = list(csv.DictReader(f))
    setup = json.loads((root / "setup.json").read_text(encoding="utf-8")) if (root / "setup.json").is_file() else {}
    by_letter = {v.get("letter"): v for v in setup.values()}
    dest = root / "judge" / f"results-{rnd}.csv"
    with open(dest, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["function", "step", "expected", "system", "result", "evidence"])
        for letter in ("A", "B"):
            folder = root / ("evidence" if rnd == "core" else f"evidence-{rnd}") / letter
            if not folder.is_dir():
                print(f"NOTE {folder.parent.name}/{letter} does not exist yet; run collect.py for that system")
                continue
            rows = score(Evidence(folder, by_letter.get(letter)), expected)
            counts = {}
            for fn, step, exp, result, why in rows:
                w.writerow([fn, step, exp, letter, result, why])
                counts[result] = counts.get(result, 0) + 1
            print(f"system {letter}: " + ", ".join(f"{k} {v}" for k, v in sorted(counts.items())))
    print(f"OK wrote {dest.as_posix()}")


if __name__ == "__main__":
    main(sys.argv)
