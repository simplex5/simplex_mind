"""The Rounds page's read (DASH-D1-031): a ticket's manual-test rounds from temporary testing trees,
reviewed twins and data/marks/ files. Every checklist, twin and mark is under tmp (conftest tmp_brain)."""

import hashlib
import json
import os
import textwrap
from pathlib import Path

import pytest

from server import checklist_steps, rounds
from server.routes.common import checklist_audit


def checklist(ticket: str, *steps: str, title: str = "Rounds test", intro: str = "") -> str:
    """A checklist whose `# Title` names `ticket` the way the brain's do (`# <title> — manual tests (<ticket>)`),
    with one box per step (`A1. First`), each with a Pass line."""
    body = "".join(f"- [ ] **{s}**\n      Pass: ok\n\n" for s in steps)
    return f"# {title} — manual tests ({ticket})\n\n{intro}\n\n## Steps\n\n{body}"


def reviewed(text: str, passes=(), fails=(), notes=()) -> str:
    """The twin the runner's Send back writes: `[x]` on each pass, a Seen block after each fail's last line, an
    Evidence block after the last line of each step in `notes` (unmarked with evidence, ruling R-D40)."""
    out, sid = [], None
    for line in text.split("\n"):
        if line.startswith("- [ ] **"):
            sid = line[8:].split(".")[0]
            line = "- [x]" + line[5:] if sid in passes else line
        out.append(line)
        if line.startswith("      Pass:") and sid in fails:
            out += ["", "      **Seen:**", "      ```", "      broke", "      ```"]
        if line.startswith("      Pass:") and sid in notes:
            out += ["", "      **Evidence:**", "      ```", "      noted", "      ```"]
    return "\n".join(out)


class World:
    def __init__(self, tmp_brain, tmp_path, live):
        self.alpha, self.beta = tmp_path / "alpha", tmp_path / "beta"
        self.alpha.mkdir()
        self.beta.mkdir()
        tmp_brain.projects_yaml.write_text(textwrap.dedent(f"""\
            machine: T9
            projects:
              alpha:
                path: {self.alpha}
                ticket_prefix: ALPH
                branch: alpha-branch
              beta:
                path: {self.beta}
                ticket_prefix: BETA
                branch: beta-branch
        """))
        tmp_brain.modules["project_resolver"].load_projects(refresh=True)
        self.live = live
        self.data = live.data_dir
        self.tdb = tmp_brain.modules["tickets.ticket_db"]

    def put(self, project: str, date: str, name: str, text: str, completed: bool = False,
            twin: str | None = None) -> Path:
        folder = (self.alpha if project == "alpha" else self.beta) / "testing" / date
        if completed:
            folder = folder / "completed"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / name).write_text(text)
        if twin is not None:
            (folder / (name[:-3] + "_reviewed.md")).write_text(twin)
        return folder / name

    def marks(self, project: str, date: str, name: str, text: str, states: dict, fp: dict | None = None) -> None:
        """A marks file as the runner's PUT writes it: each state on its step's fingerprint (or `fp`'s)."""
        fps = {s["id"]: s["fp"] for s in checklist_steps.steps(text)}
        marks = {sid: {"state": st, "seen": "", "fp": (fp or {}).get(sid, fps.get(sid, "0" * 14))}
                 for sid, st in states.items()}
        body = {"marks": marks, "sha256": hashlib.sha256(text.encode()).hexdigest(), "saved_at": 1}
        res = self.live.request("PUT", f"/api/checklists/{project}/{date}/{name}/marks", body=json.dumps(body).encode(),
                                headers={"Content-Type": "application/json"})
        assert res.status == 200, res.text

    def get(self, query: str = "") -> tuple[int, dict]:
        res = self.live.request("GET", "/api/rounds" + query)
        return res.status, json.loads(res.body)


@pytest.fixture
def world(tmp_brain, tmp_path, live) -> World:
    return World(tmp_brain, tmp_path, live)


# -- the twin and marks readers, against the web runner's rules

def test_twin_results_read_an_x_as_pass_and_a_seen_block_without_one_as_fail():
    text = "\n".join([
        "# T",
        "- [x] **A1. ticked**",
        "- [x ] **A2. hand ticked with a space**",
        "- [ ] **A3. failed**",
        "      Pass: ok",
        "",
        "      **Seen:**",
        "      ```",
        "      (nothing pasted)",
        "      ```",
        "- [ ] **A4. unmarked**",
        "- [ ] unnumbered and ticked? no",
        "- [X] second unnumbered",
        "- [x] **A1. a repeated id**",
        "- [ ] **A5. a Seen line with no fence is not a block**",
        "      **Seen:**",
        "      text",
    ]) + "\n"
    assert rounds.twin_results(text) == {"A1": "pass", "A2": "pass", "A3": "fail", "PRE2": "pass", "A1~2": "pass"}


def test_twin_results_read_an_evidence_block_without_an_x_as_unmarked():
    """An unmarked step's evidence (ruling R-D40) is no fail; with an x it is still a pass; of two blocks the one at
    the step's end counts, as marks.ts insertedBlock() reads it."""
    block = ["", "      ```", "      noted", "      ```"]

    def with_block(head):
        return [block[0], head, *block[1:]]

    text = "\n".join([
        "- [ ] **A1. noted, not marked**", "      Pass: ok", *with_block("      **Evidence:**"),
        "- [x] **A2. passed with an Evidence block**", "      Pass: ok", *with_block("      **Evidence:**"),
        "- [ ] **A3. failed**", "      Pass: ok", *with_block("      **Seen:**"),
        "- [ ] **A4. a Seen block, then an Evidence block last**", "      Pass: ok", *with_block("      **Seen:**"),
        *with_block("      **Evidence:**"),
        "- [ ] **A5. an Evidence block, then a Seen block last**", "      Pass: ok", *with_block("      **Evidence:**"),
        *with_block("      **Seen:**"),
    ]) + "\n"
    assert rounds.twin_results(text) == {"A2": "pass", "A3": "fail", "A5": "fail"}
    assert rounds.twin_results(text.replace("\n", "\r\n")) == {"A2": "pass", "A3": "fail", "A5": "fail"}


def test_a_heading_inside_pasted_evidence_or_a_quoting_fence_is_never_the_block():
    """Review F15: the block is read where export.ts inserts it (the step's end), as marks.ts insertedBlock() reads
    it, so a heading line inside the evidence or inside a fence of the step's own text is never taken for one."""
    text = "\n".join([
        "- [ ] **A1. unmarked; its Evidence holds a pasted Seen block**", "      Pass: ok",
        "", "      **Evidence:**", "      ````", "      **Seen:**", "      ```", "      x", "      ```", "      ````",
        "- [ ] **A2. failed; its What you saw holds a pasted Evidence block**", "      Pass: ok",
        "", "      **Seen:**", "      ````", "      **Evidence:**", "      ```", "      y", "      ```", "      ````",
        "- [ ] **A3. quotes an Evidence block inside its own fence**",
        "      ````", "      **Evidence:**", "      ```", "      noted", "      ```", "      ````", "      Pass: ok",
        "- [ ] **A4. quotes a Seen block inside its own fence, at its end**",
        "      ````", "", "      **Seen:**", "      ```", "      broke", "      ```", "      ````",
    ]) + "\n"
    assert rounds.twin_results(text) == {"A2": "fail"}
    assert rounds.twin_results(text.replace("\n", "\r\n")) == {"A2": "fail"}


def test_a_crlf_twin_reads_the_same():
    text = "- [x] **A1. one**\n- [ ] **A2. two**\n\n      **Seen:**\n      ```\n      x\n      ```\n"
    assert rounds.twin_results(text.replace("\n", "\r\n")) == {"A1": "pass", "A2": "fail"}


def test_the_title_and_the_name_parts():
    assert rounds.doc_title("# First\n\n# Second <!-- note -->\n- [ ] **A1. x**\n") == "Second"
    # a marker in a code span is text, as the runner shows it (DASH-D1-046)
    assert rounds.doc_title("# Round `<!-- src:` shown\n- [ ] **A1. x** -->\n") == "Round `<!-- src:` shown"
    assert rounds.name_parts("03-2026-10-17_rounds-page-manual-tests.md") == ("03", "rounds-page", "2026-10-17")
    assert rounds.name_parts("2026-10-17_old-manual-tests.md") == (None, "old", "2026-10-17")
    assert rounds.name_parts("odd-manual-tests.md") == (None, "odd-manual-tests", None)


def test_marks_count_only_on_the_step_they_were_made_on(tmp_path):
    text = checklist("ALPH-T9-001", "A1. One", "A2. Two", "A3. Three")
    steps = checklist_steps.steps(text)
    fp = {s["id"]: s["fp"] for s in steps}
    file = tmp_path / "m.json"
    file.write_text(json.dumps({"marks": {"A1": {"state": "pass", "fp": fp["A1"]},
                                          "A2": {"state": "fail", "fp": "0" * 14},     # made on another text
                                          "Z9": {"state": "fail", "fp": fp["A3"]}}}))  # no such step
    assert rounds.marks_results(file, steps) == {"A1": "pass", "A2": None, "A3": None}
    file.write_text("{not json")
    assert rounds.marks_results(file, steps) is None
    assert rounds.marks_results(tmp_path / "none.json", steps) is None


# -- the route

def test_a_tickets_rounds_run_oldest_first_with_results_from_twins_and_marks(world):
    one = checklist("ALPH-T9-001", "A1. One", "A2. Two", "A3. Three", title="First pass")
    world.put("alpha", "2026-10-10", "01-2026-10-10_rp-manual-tests.md", one, completed=True,
              twin=reviewed(one, passes={"A1"}, fails={"A2"}))
    world.put("alpha", "2026-10-11", "02-2026-10-11_rp-manual-tests.md", one, completed=True)   # no twin came back
    older_pending = world.put("alpha", "2026-10-12", "01-2026-10-12_rp-manual-tests.md", one)
    newest = world.put("alpha", "2026-10-13", "04-2026-10-13_rp-manual-tests.md", one)
    world.marks("alpha", "2026-10-12", older_pending.name, one, {"A1": "fail"})
    world.marks("alpha", "2026-10-13", newest.name, one, {"A1": "pass", "A2": "pass", "A3": None})
    # another ticket's checklist is not a round of this one
    world.put("alpha", "2026-10-13", "05-2026-10-13_other-manual-tests.md", checklist("ALPH-T9-009", "A1. X"))

    code, got = world.get("?ticket=ALPH-T9-001")
    assert code == 200
    assert [(r["n"], r["date"], r["file"]["name"], r["pending"], r["live"]) for r in got["rounds"]] == [
        ("01", "2026-10-10", "01-2026-10-10_rp-manual-tests.md", False, False),
        ("02", "2026-10-11", "02-2026-10-11_rp-manual-tests.md", False, False),
        ("03", "2026-10-12", "01-2026-10-12_rp-manual-tests.md", True, False),
        ("04", "2026-10-13", "04-2026-10-13_rp-manual-tests.md", True, True),
    ]
    # n is the place among the ticket's rounds; the file's own NN- is file.number
    assert [r["file"]["number"] for r in got["rounds"]] == ["01", "02", "01", "04"]
    assert [r["results"] for r in got["rounds"]] == [
        {"A1": "pass", "A2": "fail", "A3": None},
        {"A1": None, "A2": None, "A3": None},
        {"A1": "fail", "A2": None, "A3": None},
        {"A1": "pass", "A2": "pass", "A3": None},
    ]
    first = got["rounds"][0]
    assert first["note"] == "First pass — manual tests (ALPH-T9-001)" and first["slug"] == "rp"
    assert first["file"] == {"project": "alpha", "path_rel": "testing/2026-10-10/completed/01-2026-10-10_rp-manual-tests.md",
                             "name": "01-2026-10-10_rp-manual-tests.md", "number": "01"}
    assert first["steps"] == [{"id": "A1", "title": "One"}, {"id": "A2", "title": "Two"}, {"id": "A3", "title": "Three"}]


def test_a_checklist_citing_two_tickets_is_a_round_of_each_across_projects(world):
    both = checklist("ALPH-T9-001 and BETA-T9-002", "A1. One")
    world.put("alpha", "2026-10-10", "01-2026-10-10_a-manual-tests.md", checklist("ALPH-T9-001", "A1. One"))
    world.put("beta", "2026-10-12", "01-2026-10-12_b-manual-tests.md", both)
    _, a = world.get("?ticket=ALPH-T9-001")
    _, b = world.get("?ticket=BETA-T9-002")
    assert [(r["n"], r["file"]["project"], r["file"]["name"]) for r in a["rounds"]] == [
        ("01", "alpha", "01-2026-10-10_a-manual-tests.md"), ("02", "beta", "01-2026-10-12_b-manual-tests.md")]
    assert [(r["n"], r["file"]["project"]) for r in b["rounds"]] == [("01", "beta")]
    # each is the newest pending round of its own ticket
    assert a["rounds"][1]["live"] and b["rounds"][0]["live"] and not a["rounds"][0]["live"]


# The header of a real checklist (simplex_mind testing/2026-09-06/completed/08-2026-09-06_memory-duplicate-
# guard-manual-tests.md): its own ticket in the title, another ticket inside the Branch under test line's branch
# name, a passing "(SIMP-D2-096)" mention in the intro, and a step citing a third ticket.
REAL_INTRO = """Mark each box `[x]` when the step passed, or paste what you saw under it. Ticket SIMP-D2-094 closes only on your marks.

**Verified against:** bf0456a
**Covers:** src/utils/agent_skills/memory/memory_write.py
**Branch under test:** feature/SIMP-D2-093-memory-hygiene — this check is only valid on a checkout that carries the
code (a different branch runs different code; verify after the merge, not before).

Re-issued 2026-09-06 after round 07 showed that `<N>`-style placeholders inside commands do
not survive a paste (SIMP-D2-096): every command below runs exactly as written."""


def test_a_checklist_is_a_round_only_of_the_tickets_its_title_names(world):
    text = checklist("SIMP-D2-094", "A1. Same check as SIMP-D2-100 made", "A2. Two",
                     title="Memory near-duplicate guard", intro=REAL_INTRO)
    name = "08-2026-09-06_memory-duplicate-guard-manual-tests.md"
    world.put("alpha", "2026-09-06", name, text, completed=True)
    # the branch name (093), the intro's passing mention (096), a step citing a ticket (100): none makes it a round
    for other in ("SIMP-D2-093", "SIMP-D2-096", "SIMP-D2-100"):
        assert world.get("?ticket=" + other)[1]["rounds"] == [], other
    _, named = world.get("?ticket=SIMP-D2-094")
    assert [r["file"]["name"] for r in named["rounds"]] == [name]
    # its prefix names the brain, though the checklist lives in alpha
    assert named["tickets"] == [{"id": "SIMP-D2-094", "project": "simplex_mind", "rounds": 1, "newest": "2026-09-06"}]
    # the checklist list still shows every id the file cites, and names the title's apart
    res = world.live.request("GET", "/api/checklists?project=alpha")
    (row,) = json.loads(res.body)
    assert row["ticket_ids"] == ["SIMP-D2-094", "SIMP-D2-093", "SIMP-D2-096", "SIMP-D2-100"]
    assert row["round_ticket_ids"] == ["SIMP-D2-094"]


def test_a_checklist_names_its_tickets_in_its_title_and_its_closing_sentence_only():
    refs = checklist_audit().ticket_refs
    # the title (a comment in it names nothing), then the scaffold's sentence (checklist_new.py)
    scaffold = ("# Title ALPH-T9-001 <!-- ALPH-T9-009 -->\n\nMark each box `[x]` when the step passed. Send the file\n"
                "back as `x_reviewed.md`. Ticket ALPH-T9-002 closes only on your marks.\n\n"
                "**Ticket:** ALPH-T9-003\n## Steps\n- [ ] ALPH-T9-004\n")
    assert rounds.named_ids(scaffold, refs) == ["ALPH-T9-001", "ALPH-T9-002"]
    # the hand-written plural, wrapped over a line, and the singular "mark"
    plural = "# Plain title\n\nThe fix is in. Tickets ALPH-T9-005,\nALPH-T9-006 and ALPH-T9-007 close only on your marks.\n"
    assert rounds.named_ids(plural, refs) == ["ALPH-T9-005", "ALPH-T9-006", "ALPH-T9-007"]
    assert rounds.named_ids("# T\n\nTicket ALPH-T9-008 closes only on your mark.\n", refs) == ["ALPH-T9-008"]
    # the reviewer's negative cases: a Branch under test line, a passing mention, a sentence naming no id
    negative = ("# Plain title\n\n**Branch under test:** feature/SIMP-D2-093-memory-hygiene — only valid there.\n\n"
                "Re-issued after placeholders did not survive a paste (SIMP-D2-096): commands run as written.\n"
                "Shipped for SIMP-D2-100. These tickets close only on your marks.\n")
    assert rounds.named_ids(negative, refs) == []
    assert rounds.named_ids("no title ALPH-T9-001\n", refs) == []


def test_a_closing_sentence_makes_a_round_where_the_title_names_no_ticket(world):
    # simplex_mind testing/2026-10-13/04-2026-10-13_statusline-live-copy: the ticket is on the intro line only
    intro = ("Mark each box `[x]` when the step passed. Send the file back as\n"
             "`04-2026-10-13_statusline-live-copy-manual-tests_reviewed.md`. Ticket ALPH-T9-087 closes only on your marks.\n\n"
             "**Branch under test:** feature/ALPH-T9-050-statusline (SIMP-D2-143 started it)")
    text = f"# Statusline live copy — manual tests\n\n{intro}\n\n## Steps\n\n- [ ] **A1. One**\n"
    world.put("alpha", "2026-10-13", "04-2026-10-13_statusline-live-copy-manual-tests.md", text)
    assert len(world.get("?ticket=ALPH-T9-087")[1]["rounds"]) == 1
    for other in ("ALPH-T9-050", "SIMP-D2-143"):
        assert world.get("?ticket=" + other)[1]["rounds"] == [], other
    assert [t["id"] for t in world.get()[1]["tickets"]] == ["ALPH-T9-087"]


def test_a_checklist_a_ticket_records_is_its_round_also_after_it_moved_to_completed(world):
    # a checklist whose text names no ticket at all (the 2026-09-05 backlog sweeps), recorded on a ticket
    text = "# Backlog sweep — manual tests\n\n## Steps\n\n- [ ] **A1. One** cites ALPH-T9-900\n"
    name = "01-2026-10-10_backlog-sweep-manual-tests.md"
    path = world.put("alpha", "2026-10-10", name, text)
    got = world.tdb.create_ticket(target="alpha", ticket_type="task", title="sweep")
    tid = got["ticket"]["id"] if "ticket" in got else got["id"]
    assert world.tdb.update_ticket(tid, target="alpha", checklist=str(path))["success"]
    _, rows = world.get("?ticket=" + tid)
    assert [r["file"]["name"] for r in rows["rounds"]] == [name]
    assert [t["id"] for t in rows["tickets"]] == [tid]                     # not ALPH-T9-900, cited in a step
    (row,) = json.loads(world.live.request("GET", "/api/checklists?project=alpha").body)
    assert row["round_ticket_ids"] == [tid] and row["ticket_ids"] == ["ALPH-T9-900"]
    # simplex checklist complete moves it under its day's completed/ folder; the recorded path still finds it
    done = path.parent / "completed"
    done.mkdir()
    path.rename(done / name)
    _, rows = world.get("?ticket=" + tid)
    assert [(r["file"]["path_rel"], r["pending"]) for r in rows["rounds"]] == [(f"testing/2026-10-10/completed/{name}", False)]


def _recording_ticket(world, path: Path, title: str = "sweep") -> str:
    got = world.tdb.create_ticket(target="alpha", ticket_type="task", title=title)
    tid = got["ticket"]["id"] if "ticket" in got else got["id"]
    assert world.tdb.update_ticket(tid, target="alpha", checklist=str(path))["success"]
    return tid


def _round_ids(world, project: str = "alpha") -> dict:
    res = world.live.request("GET", "/api/checklists?project=" + project)
    assert res.status == 200, res.text
    return {r["name"]: r["round_ticket_ids"] for r in json.loads(res.body)}


def test_a_recorded_checklist_reached_through_symlinked_folders_keeps_its_registered_path_and_its_round(
        world, tmp_brain, tmp_path):
    """DASH-D1-044 F1: a ticket's checklist_path_rel reads as registered, as the checklist list's path_rel
    does, and the recorded file is still matched to its rounds through the symlinks."""
    shared = tmp_path / "shared-testing"
    (world.alpha / "testing").mkdir()
    (world.alpha / "testing").rename(shared)
    (world.alpha / "testing").symlink_to(shared, target_is_directory=True)
    link = tmp_path / "alpha-link"
    link.symlink_to(world.alpha, target_is_directory=True)
    tmp_brain.projects_yaml.write_text(tmp_brain.projects_yaml.read_text().replace(f"path: {world.alpha}\n", f"path: {link}\n"))
    tmp_brain.modules["project_resolver"].load_projects(refresh=True)
    name = "01-2026-10-10_backlog-sweep-manual-tests.md"
    world.put("alpha", "2026-10-10", name, "# Backlog sweep — manual tests\n\n## Steps\n\n- [ ] **A1. One**\n")
    tid = _recording_ticket(world, link / "testing" / "2026-10-10" / name)
    res = world.live.request("GET", f"/api/tickets/{tid}")
    assert res.status == 200, res.text
    one = json.loads(res.body)
    # computed from the resolved folders it was the shared tree's full real path
    assert (one["checklist_project"], one["checklist_path_rel"]) == ("alpha", f"testing/2026-10-10/{name}")
    assert _round_ids(world)[name] == [tid]
    _, rows = world.get("?ticket=" + tid)
    assert [r["file"]["path_rel"] for r in rows["rounds"]] == [f"testing/2026-10-10/{name}"]


@pytest.fixture
def recorded_reads(world, monkeypatch):
    """The brain's list_tickets calls the recorded-paths read makes (include_merged), by project, on an empty cache."""
    from server.routes import checklists as checklist_routes
    from server.routes.common import ticket_db
    monkeypatch.setattr(checklist_routes, "_recorded_cache", {}, raising=False)
    tdb, real, calls = ticket_db(), ticket_db().list_tickets, []

    def spy(*args, **kwargs):
        if kwargs.get("include_merged"):
            calls.append(kwargs.get("target"))
        return real(*args, **kwargs)
    monkeypatch.setattr(tdb, "list_tickets", spy)
    return calls


def test_recorded_paths_are_read_once_until_that_tickets_db_changes(world, recorded_reads):
    """DASH-D1-031 F4: the Checklists list and the Issues screen poll every 5 s; each tickets.db is read
    again only when it was written."""
    first = world.put("alpha", "2026-10-10", "01-2026-10-10_a-manual-tests.md", "# A — manual tests\n\n- [ ] **A1. One**\n")
    second = world.put("alpha", "2026-10-11", "01-2026-10-11_b-manual-tests.md", "# B — manual tests\n\n- [ ] **A1. One**\n")
    tid = _recording_ticket(world, first)
    assert _round_ids(world)[first.name] == [tid]
    assert _round_ids(world)[first.name] == [tid]
    world.get("?ticket=" + tid)
    assert recorded_reads.count("alpha") == 1   # three reads, one read of alpha's tickets.db
    other = _recording_ticket(world, second, title="second sweep")
    ids = _round_ids(world)
    assert (ids[first.name], ids[second.name]) == ([tid], [other])   # the write is seen at once
    assert recorded_reads.count("alpha") == 2


def test_one_unreadable_tickets_db_records_nothing_for_that_project_only(world):
    """DASH-D1-031 F5: a broken beta tickets.db leaves alpha's recorded rounds, the Checklists list and
    the Rounds page answering."""
    path = world.put("alpha", "2026-10-10", "01-2026-10-10_backlog-sweep-manual-tests.md",
                     "# Backlog sweep — manual tests\n\n## Steps\n\n- [ ] **A1. One**\n")
    tid = _recording_ticket(world, path)
    (world.beta / "database").mkdir()
    (world.beta / "database" / "tickets.db").write_bytes(b"this is not a sqlite database " * 64)
    assert _round_ids(world)[path.name] == [tid]
    code, rows = world.get("?ticket=" + tid)
    assert code == 200 and [r["file"]["name"] for r in rows["rounds"]] == [path.name]
    assert [t["id"] for t in world.get()[1]["tickets"]] == [tid]


def test_the_newest_pending_round_is_live_even_when_a_completed_round_is_newer(world):
    text = checklist("ALPH-T9-001", "A1. One")
    world.put("alpha", "2026-10-10", "01-2026-10-10_a-manual-tests.md", text)
    world.put("alpha", "2026-10-12", "01-2026-10-12_a-manual-tests.md", text, completed=True)
    _, got = world.get("?ticket=ALPH-T9-001")
    assert [r["live"] for r in got["rounds"]] == [True, False]
    world.put("alpha", "2026-10-09", "01-2026-10-09_a-manual-tests.md", text, completed=True)
    _, got = world.get("?ticket=ALPH-T9-001")
    assert [(r["n"], r["live"]) for r in got["rounds"]] == [("01", False), ("02", True), ("03", False)]


def test_a_pending_round_reads_its_twin_only_when_no_marks_file_exists(world):
    text = checklist("ALPH-T9-001", "A1. One", "A2. Two")
    name = "01-2026-10-10_a-manual-tests.md"
    world.put("alpha", "2026-10-10", name, text, twin=reviewed(text, passes={"A1"}, fails={"A2"}))
    _, got = world.get("?ticket=ALPH-T9-001")
    assert got["rounds"][0]["results"] == {"A1": "pass", "A2": "fail"}
    world.marks("alpha", "2026-10-10", name, text, {"A2": "pass"})
    _, got = world.get("?ticket=ALPH-T9-001")
    assert got["rounds"][0]["results"] == {"A1": None, "A2": "pass"}


def test_a_round_reads_a_twin_steps_evidence_block_as_unmarked_with_a_pasted_seen_block_inside(world):
    """A2's Evidence holds a pasted twin excerpt with a Seen block: unmarked, never fail (review F15)."""
    text = checklist("ALPH-T9-001", "A1. One", "A2. Two", "A3. Three")
    twin = reviewed(text, passes={"A1"}, fails={"A3"}).replace("      Pass: ok\n\n- [ ] **A3.", "\n".join([
        "      Pass: ok", "", "      **Evidence:**", "      ````", "      **Seen:**", "      ```", "      x", "      ```",
        "      ````", "", "- [ ] **A3."]), 1)
    assert "**Evidence:**" in twin
    world.put("alpha", "2026-10-10", "01-2026-10-10_a-manual-tests.md", text, completed=True, twin=twin)
    _, got = world.get("?ticket=ALPH-T9-001")
    assert got["rounds"][0]["results"] == {"A1": "pass", "A2": None, "A3": "fail"}


def test_a_completed_rounds_marks_file_is_never_read(world):
    text = checklist("ALPH-T9-001", "A1. One")
    name = "01-2026-10-10_a-manual-tests.md"
    world.put("alpha", "2026-10-10", name, text, completed=True, twin=reviewed(text))
    fp = checklist_steps.steps(text)[0]["fp"]
    marks = world.data / "marks" / "alpha" / "2026-10-10"
    marks.mkdir(parents=True)
    (marks / (name + ".json")).write_text(json.dumps({"marks": {"A1": {"state": "fail", "fp": fp}}}))
    _, got = world.get("?ticket=ALPH-T9-001")
    assert got["rounds"][0]["results"] == {"A1": None}


def test_a_renamed_or_renumbered_step_keeps_its_own_id_and_title_in_each_round(world):
    old = checklist("ALPH-T9-001", "A1. Open the page", "A2. Sort by date")
    new = checklist("ALPH-T9-001", "A1. Open the Rounds page", "A3. Sort by date")
    world.put("alpha", "2026-10-10", "01-2026-10-10_a-manual-tests.md", old, completed=True,
              twin=reviewed(old, passes={"A1"}, fails={"A2"}))
    name = "01-2026-10-11_a-manual-tests.md"
    world.put("alpha", "2026-10-11", name, new)
    # a mark made on the old text of A1 (its fingerprint) is not moved onto the renamed A1
    world.marks("alpha", "2026-10-11", name, new, {"A1": "fail", "A3": "pass"},
                fp={"A1": checklist_steps.steps(old)[0]["fp"]})
    _, got = world.get("?ticket=ALPH-T9-001")
    r1, r2 = got["rounds"]
    assert r1["steps"] == [{"id": "A1", "title": "Open the page"}, {"id": "A2", "title": "Sort by date"}]
    assert r2["steps"] == [{"id": "A1", "title": "Open the Rounds page"}, {"id": "A3", "title": "Sort by date"}]
    assert r1["results"] == {"A1": "pass", "A2": "fail"}
    assert r2["results"] == {"A1": None, "A3": "pass"}


def test_rounds_by_slug_need_the_project(world):
    world.put("alpha", "2026-10-10", "01-2026-10-10_page-manual-tests.md", checklist("ALPH-T9-001", "A1. One"))
    world.put("alpha", "2026-10-11", "02-2026-10-11_page-manual-tests.md", checklist("ALPH-T9-002", "A1. One"))
    world.put("alpha", "2026-10-11", "03-2026-10-11_other-manual-tests.md", checklist("ALPH-T9-002", "A1. One"))
    world.put("beta", "2026-10-11", "01-2026-10-11_page-manual-tests.md", checklist("BETA-T9-001", "A1. One"))
    code, got = world.get("?project=alpha&slug=page")
    assert code == 200
    assert [(r["n"], r["file"]["name"]) for r in got["rounds"]] == [
        ("01", "01-2026-10-10_page-manual-tests.md"), ("02", "02-2026-10-11_page-manual-tests.md")]
    assert world.get("?slug=page")[0] == 400
    assert world.get("?project=alpha")[0] == 400
    assert world.get("?project=nope&slug=page")[0] == 404


def test_the_picker_names_every_ticket_with_rounds_its_project_count_and_newest_date(world):
    world.put("alpha", "2026-10-10", "01-2026-10-10_a-manual-tests.md", checklist("ALPH-T9-001", "A1. One"))
    world.put("alpha", "2026-10-12", "01-2026-10-12_a-manual-tests.md", checklist("ALPH-T9-001", "A1. One"),
              completed=True)
    # a SIMP-style id whose prefix no project registers: the project holding its newest round
    world.put("beta", "2026-10-11", "01-2026-10-11_b-manual-tests.md", checklist("ALPH-T9-001 ZZZ-T9-004", "A1. One"))
    code, got = world.get()
    assert code == 200 and got["rounds"] == []
    assert got["tickets"] == [
        {"id": "ALPH-T9-001", "project": "alpha", "rounds": 3, "newest": "2026-10-12"},
        {"id": "ZZZ-T9-004", "project": "beta", "rounds": 1, "newest": "2026-10-11"},
    ]
    assert world.get("?ticket=NOPE-T9-001")[1]["rounds"] == []


def test_a_checklist_outside_the_tree_or_a_summary_is_not_a_round(world, tmp_path):
    outside = tmp_path / "outside-manual-tests.md"
    outside.write_text(checklist("ALPH-T9-001", "A1. One"))
    day = world.alpha / "testing" / "2026-10-10"
    day.mkdir(parents=True)
    (day / "02-2026-10-10_link-manual-tests.md").symlink_to(outside)
    (day / "00-REVIEW_SUMMARY-manual-tests.md").write_text(checklist("ALPH-T9-001", "A1. One"))
    _, got = world.get("?ticket=ALPH-T9-001")
    assert got["rounds"] == [] and got["tickets"] == []


def test_the_read_writes_nothing(world):
    text = checklist("ALPH-T9-001", "A1. One")
    world.put("alpha", "2026-10-10", "01-2026-10-10_a-manual-tests.md", text, completed=True, twin=reviewed(text))
    world.put("alpha", "2026-10-11", "01-2026-10-11_a-manual-tests.md", text)
    world.marks("alpha", "2026-10-11", "01-2026-10-11_a-manual-tests.md", text, {"A1": "pass"})

    def snapshot() -> dict:
        out = {}
        for root in (world.alpha, world.beta, world.data):
            for dirpath, _, files in os.walk(root):
                for f in files:
                    p = Path(dirpath) / f
                    out[p] = (p.read_bytes(), p.stat().st_mtime_ns)
        return out
    before = snapshot()
    for query in ("", "?ticket=ALPH-T9-001", "?project=alpha&slug=a"):
        assert world.get(query)[0] == 200
    assert snapshot() == before


def test_the_route_needs_the_token(world):
    assert world.live.request("GET", "/api/rounds?ticket=ALPH-T9-001", token=False).status == 401
