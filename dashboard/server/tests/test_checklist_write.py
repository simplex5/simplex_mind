"""The checklist runner's write routes (DASH-D1-004): the shape check, Send back, and marks.

The checklists are the web fixtures (web/src/checklist/__fixtures__/, read here, never copied
into a second folder), placed in a tmp testing tree of a tmp brain. A "real export" is made by
the web's own exportReviewed(), run by node over the TypeScript sources.
"""

import hashlib
import json
import os
import shutil
import subprocess
import textwrap
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote

import pytest

from server import reviewed

REPO = Path(__file__).resolve().parents[2]
WEB_CHECKLIST = REPO / "web" / "src" / "checklist"
FIXTURES = WEB_CHECKLIST / "__fixtures__"
DAY, DONE_DAY = "2026-10-16", "2026-10-15"
BATTERY = "01-2026-10-16_recall-battery-manual-tests.md"
CRLF = "90-2026-10-16_synthetic-crlf-manual-tests.md"
NO_EOL = "91-2026-10-16_synthetic-no-final-newline-manual-tests.md"
COMPLETED = "02-2026-10-15_recall-measure-manual-tests.md"
SECRET = "SECRET-OUTSIDE-TESTING"

# For each checklist: the first step passes with evidence, the second fails with text, the third
# fails with nothing pasted, a PRE box passes, the last step fails with a pasted fence, and the
# first step still unmarked gets evidence with no mark (an Evidence block, ruling R-D40).
NODE_EXPORT = """
import { parseChecklist } from %(parse)s;
import { exportReviewed } from %(export)s;
let input = "";
for await (const chunk of process.stdin) input += chunk;
const out = JSON.parse(input).map((raw) => {
  const doc = parseChecklist(raw);
  const it = doc.items, marks = {};
  if (it[0]) marks[it[0].id] = { state: "pass", seen: "evidence one" };
  if (it[1]) marks[it[1].id] = { state: "fail", seen: "saw\\nthat" };
  if (it[2]) marks[it[2].id] = { state: "fail", seen: "" };
  const pre = it.find((i) => i.id.startsWith("PRE") && !marks[i.id]);
  if (pre) marks[pre.id] = { state: "pass", seen: "" };
  const last = it[it.length - 1];
  if (last && it.length > 3) marks[last.id] = { state: "fail", seen: "```\\nfence\\n```" };
  const note = it.find((i) => !marks[i.id]);
  if (note) marks[note.id] = { state: null, seen: "noted\\nvalue" };
  return { text: exportReviewed(raw, doc, marks), marked: Object.keys(marks),
           items: it.map((i) => ({ id: i.id, line: i.line, end: i.end })) };
});
process.stdout.write(JSON.stringify(out));
"""


def raw(name: str) -> str:
    return (FIXTURES / name).read_bytes().decode("utf-8")


def sha(name: str) -> str:
    """The checklist's SHA-256 as the file route gives it and Send back returns it."""
    return hashlib.sha256((FIXTURES / name).read_bytes()).hexdigest()


def fixture_names() -> list[str]:
    return sorted(p.name for p in FIXTURES.glob("*.md"))


def ts_export(texts: list[str]) -> list[dict]:
    node = shutil.which("node")
    assert node, "node (v22, as web/ needs) must be on PATH: the real export comes from web/src/checklist/export.ts"
    script = NODE_EXPORT % {"parse": json.dumps((WEB_CHECKLIST / "parse.ts").as_uri()),
                            "export": json.dumps((WEB_CHECKLIST / "export.ts").as_uri())}
    res = subprocess.run([node, "--no-warnings", "--input-type=module", "-e", script], input=json.dumps(texts),
                         capture_output=True, text=True, encoding="utf-8", timeout=60, cwd=REPO / "web")
    assert res.returncode == 0, res.stderr
    return json.loads(res.stdout)


@pytest.fixture(scope="module")
def exports() -> dict[str, dict]:
    names = fixture_names()
    return dict(zip(names, ts_export([raw(n) for n in names])))


# -- the shape check

def test_there_are_ten_fixtures_and_node_reads_them_with_their_line_endings(exports):
    assert len(exports) == 10
    assert "\r\n" in raw(CRLF) and not raw(NO_EOL).endswith("\n")
    assert exports[CRLF]["text"].replace("\r\n", "").count("\n") == 0


@pytest.mark.parametrize("name", fixture_names())
def test_the_shape_check_accepts_a_real_export(exports, name):
    original, got = raw(name), exports[name]
    assert reviewed.marks_only(original, original)
    assert got["text"] != original and len(got["marked"]) >= 3
    assert reviewed.marks_only(original, got["text"])


def test_the_server_finds_the_step_ends_the_web_parser_finds(exports):
    for name, got in exports.items():
        lines = raw(name).split("\n")
        assert reviewed.step_ends(lines) == {i["end"] for i in got["items"]}, name


def _lines(name, exports):
    return raw(name).split("\n"), exports[name]["text"].split("\n")


def test_it_rejects_a_changed_word(exports):
    original, out = _lines(BATTERY, exports)
    i = next(k for k, line in enumerate(out) if "scratch folder" in line)
    out[i] = out[i].replace("scratch folder", "scratch drawer")
    assert not reviewed.marks_only("\n".join(original), "\n".join(out))


def test_it_rejects_an_added_line_outside_a_seen_block(exports):
    original, out = _lines(BATTERY, exports)
    for at in (1, len(out) - 1):
        bad = [*out[:at], "an added line", *out[at:]]
        assert not reviewed.marks_only("\n".join(original), "\n".join(bad)), at
    assert not reviewed.marks_only("\n".join(original), "\n".join(out) + "\n")      # a newline added at the end


def test_it_rejects_a_tick_on_a_line_the_original_had_not_as_a_box(exports):
    original, out = _lines(BATTERY, exports)
    intro = next(k for k, line in enumerate(original) if line.startswith("Mark each box"))
    out[intro] = "- [x] " + out[intro]
    assert not reviewed.marks_only("\n".join(original), "\n".join(out))
    # a box line of the original that was already ticked does not turn back to unticked
    done = raw("02-2026-09-05_backlog-sweep-round2-manual-tests.md")
    ticked = next(line for line in done.split("\n") if line.startswith("- [x]"))
    assert not reviewed.marks_only(done, done.replace(ticked, "- [ ]" + ticked[5:], 1))


def test_it_rejects_a_seen_block_in_the_middle_of_a_step(exports):
    original = raw(BATTERY)
    lines = original.split("\n")
    a1 = next(i for i in exports[BATTERY]["items"] if i["id"] == "A1")
    assert a1["end"] > a1["line"] + 1
    block = ["", reviewed.SEEN_LINE, "      ```", "      what I saw", "      ```"]
    middle = [*lines[:a1["line"] + 1], *block, *lines[a1["line"] + 1:]]
    assert not reviewed.marks_only(original, "\n".join(middle))
    after_end = [*lines[:a1["end"] + 1], *block, *lines[a1["end"] + 1:]]
    assert reviewed.marks_only(original, "\n".join(after_end))          # the same block where it belongs


def test_it_rejects_a_broken_or_doubled_seen_block(exports):
    original = raw(BATTERY)
    lines = original.split("\n")
    end = next(i for i in exports[BATTERY]["items"] if i["id"] == "A1")["end"]

    def with_block(block):
        return "\n".join([*lines[:end + 1], *block, *lines[end + 1:]])

    good = ["", reviewed.SEEN_LINE, "      ```", "      x", "      ```"]
    assert reviewed.marks_only(original, with_block(good))
    assert not reviewed.marks_only(original, with_block(["", reviewed.SEEN_LINE, "      ```", "x", "      ```"]))
    assert not reviewed.marks_only(original, with_block(["", reviewed.SEEN_LINE, "      ```", "      x"]))
    assert not reviewed.marks_only(original, with_block(["", reviewed.SEEN_LINE, "      ```", "      x", "      ````"]))
    assert not reviewed.marks_only(original, with_block(good + good))


def test_the_shape_check_accepts_an_unmarked_steps_evidence_block_and_nothing_else(exports):
    original = raw(BATTERY)
    text = exports[BATTERY]["text"]
    assert reviewed.EVIDENCE_LINE + "\n      ```\n      noted\n      value\n      ```" in text
    assert reviewed.marks_only(original, text)
    lines = original.split("\n")
    a1 = next(i for i in exports[BATTERY]["items"] if i["id"] == "A1")

    def at(where, block):
        return "\n".join([*lines[:where + 1], *block, *lines[where + 1:]])

    good = ["", reviewed.EVIDENCE_LINE, "      ```", "      x", "      ```"]
    assert reviewed.marks_only(original, at(a1["end"], good))
    assert not reviewed.marks_only(original, at(a1["line"], good))                                  # in the middle of the step
    assert not reviewed.marks_only(original, at(a1["end"], ["", reviewed.EVIDENCE_LINE, "      ```", "x", "      ```"]))
    assert not reviewed.marks_only(original, at(a1["end"], ["", reviewed.EVIDENCE_LINE, "      ```", "      x"]))
    assert not reviewed.marks_only(original, at(a1["end"], ["", "      **Evidence**", "      ```", "      x", "      ```"]))
    assert not reviewed.marks_only(original, at(a1["end"], good + good))
    assert not reviewed.marks_only(original, at(a1["end"], good).replace("scratch folder", "scratch drawer", 1))


# -- the routes

@dataclass
class Tree:
    alpha: Path
    testing: Path
    outside: Path


@pytest.fixture
def tree(tmp_brain, tmp_path) -> Tree:
    alpha = tmp_path / "alpha"
    testing = alpha / "testing"
    (testing / DAY).mkdir(parents=True)
    (testing / DONE_DAY / "completed").mkdir(parents=True)
    tmp_brain.projects_yaml.write_text(textwrap.dedent(f"""\
        machine: T9
        projects:
          alpha:
            path: {alpha}
            ticket_prefix: ALPH
            branch: alpha-branch
    """))
    for name in fixture_names():
        if "_reviewed" not in name:
            (testing / DAY / name).write_bytes((FIXTURES / name).read_bytes())
    (testing / DONE_DAY / "completed" / COMPLETED).write_bytes((FIXTURES / COMPLETED).read_bytes())
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "secret-manual-tests.md").write_text(SECRET)
    return Tree(alpha, testing, outside)


def url(name: str, suffix: str = "", day: str = DAY) -> str:
    return f"/api/checklists/alpha/{day}/{quote(name, safe='')}{suffix}"


def call(live, method: str, path: str, body=None, headers: dict | None = None):
    hdrs = {"Content-Type": "application/json", **(headers or {})}
    res = live.request(method, path, headers=hdrs, body=None if body is None else json.dumps(body).encode())
    return res.status, json.loads(res.body)


def twin(tree: Tree, name: str = BATTERY, day: str = DAY) -> Path:
    return tree.testing / day / name.replace(".md", "_reviewed.md")


def test_send_back_writes_the_twin_exactly_and_answers_the_line_for_claude(tree, live, exports):
    text = exports[BATTERY]["text"]
    status, body = call(live, "POST", url(BATTERY, "/reviewed"), {"text": text, "overwrite": False, "sha256": sha(BATTERY)})
    assert status == 200, body
    path = twin(tree)
    assert body == {"path_abs": str(path), "path_rel": f"testing/{DAY}/{path.name}",
                    "line_for_claude": f"reviewed: {path}"}
    assert path.read_bytes() == text.encode("utf-8")
    assert not path.read_bytes().startswith(b"\xef\xbb\xbf")
    assert sorted(p.name for p in (tree.testing / DAY).iterdir() if p.name.startswith(".")) == []   # no temp file left


@pytest.mark.parametrize("name", [CRLF, NO_EOL])
def test_send_back_keeps_crlf_and_a_missing_final_newline(tree, live, exports, name):
    status, body = call(live, "GET", url(name))
    assert (status, body["text"], body["pending"], body["sha256"]) == (200, raw(name), True, sha(name))
    text = exports[name]["text"]
    status, body = call(live, "POST", url(name, "/reviewed"), {"text": text, "sha256": sha(name)})
    assert status == 200, body
    assert twin(tree, name).read_bytes() == text.encode("utf-8")


def test_an_existing_twin_is_409_without_overwrite_and_replaced_with_it(tree, live, exports):
    first = exports[BATTERY]["text"]
    assert call(live, "POST", url(BATTERY, "/reviewed"), {"text": first, "sha256": sha(BATTERY)})[0] == 200
    second = raw(BATTERY).replace("- [ ] **A1.", "- [x] **A1.", 1)
    assert second != first
    status, body = call(live, "POST", url(BATTERY, "/reviewed"), {"text": second, "overwrite": False, "sha256": sha(BATTERY)})
    assert (status, body) == (409, {"error": "reviewed twin exists", "path_rel": f"testing/{DAY}/{twin(tree).name}"})
    assert twin(tree).read_text() == first
    status, body = call(live, "POST", url(BATTERY, "/reviewed"), {"text": second, "overwrite": True, "sha256": sha(BATTERY)})
    assert status == 200, body
    assert twin(tree).read_text() == second


@pytest.mark.parametrize("shared_testing", [False, True], ids=["project-link", "project-and-testing-link"])
def test_the_file_route_and_send_back_name_the_path_as_the_list_does_through_a_symlinked_project(
        tree, live, exports, tmp_brain, tmp_path, shared_testing):
    """DASH-D1-044: a project registered through a symlink, its testing folder a symlink to a tree
    elsewhere too in the second case: the file route's and Send back's path_rel are the list's, which
    is relative to the folder as registered (as verify.py's). Computed from the resolved folder they
    were the full real path of the shared tree in the second case."""
    if shared_testing:
        shared = tmp_path / "shared-testing"
        tree.testing.rename(shared)
        tree.testing.symlink_to(shared, target_is_directory=True)
    link = tmp_path / "alpha-link"
    link.symlink_to(tree.alpha, target_is_directory=True)
    text = tmp_brain.projects_yaml.read_text().replace(f"path: {tree.alpha}\n", f"path: {link}\n")
    tmp_brain.projects_yaml.write_text(text)
    want = f"testing/{DAY}/{BATTERY}"
    status, rows = call(live, "GET", "/api/checklists?project=alpha")
    assert status == 200
    assert next(r for r in rows if r["name"] == BATTERY)["path_rel"] == want
    status, body = call(live, "GET", url(BATTERY))
    assert (status, body["path_rel"]) == (200, want)
    status, body = call(live, "POST", url(BATTERY, "/reviewed"), {"text": exports[BATTERY]["text"], "sha256": sha(BATTERY)})
    assert (status, body["path_rel"]) == (200, want.replace(".md", "_reviewed.md"))
    status, body = call(live, "POST", url(BATTERY, "/reviewed"), {"text": exports[BATTERY]["text"], "sha256": sha(BATTERY)})
    assert (status, body) == (409, {"error": "reviewed twin exists", "path_rel": want.replace(".md", "_reviewed.md")})


def test_text_that_is_not_the_checklist_with_marks_is_422_and_writes_nothing(tree, live, exports):
    bad = exports[BATTERY]["text"].replace("scratch folder", "scratch drawer", 1)
    status, body = call(live, "POST", url(BATTERY, "/reviewed"), {"text": bad, "sha256": sha(BATTERY)})
    assert (status, body) == (422, {"error": "reviewed text is not the checklist with marks"})
    assert not twin(tree).exists()


def test_a_completed_checklist_is_403(tree, live, exports):
    status, body = call(live, "GET", url(COMPLETED, day=DONE_DAY))
    assert (status, body["pending"]) == (200, False)
    status, body = call(live, "POST", url(COMPLETED, "/reviewed", day=DONE_DAY), {"text": raw(COMPLETED), "sha256": sha(COMPLETED)})
    assert (status, body) == (403, {"error": "a completed checklist is read only"})
    assert not twin(tree, COMPLETED, f"{DONE_DAY}/completed").exists()
    status, _ = call(live, "PUT", url(COMPLETED, "/marks", day=DONE_DAY), {"marks": {}, "sha256": sha(COMPLETED), "saved_at": 1})
    assert status == 403


def test_a_completed_checklists_marks_file_is_never_read_nor_touched(tree, live):
    """F4: the read-only view shows the returned twin; a marks file left from the pending days
    (unscrubbed evidence) is not read, written or deleted."""
    old = live.data_dir / "marks" / "alpha" / DONE_DAY / (COMPLETED + ".json")
    old.parent.mkdir(parents=True)
    old.write_text('{"sha256": null, "marks": {"A1": {"state": "pass", "seen": "unscrubbed", "fp": "x"}}}')
    before = old.read_bytes()
    assert call(live, "GET", url(COMPLETED, "/marks", day=DONE_DAY)) == (403, {"error": "a completed checklist is read only"})
    assert call(live, "PUT", url(COMPLETED, "/marks", day=DONE_DAY), {"marks": {}, "sha256": sha(COMPLETED), "saved_at": 1})[0] == 403
    assert old.read_bytes() == before


@pytest.mark.parametrize("path", [
    f"/api/checklists/alpha/{DAY}/" + quote("../../../outside/secret-manual-tests.md", safe="") + "/reviewed",
    f"/api/checklists/alpha/{quote('../../outside', safe='')}/secret-manual-tests.md/reviewed",
    url(BATTERY.replace(".md", "_reviewed.md"), "/reviewed"),                      # a twin is never an original
])
def test_a_path_out_of_the_testing_tree_is_refused_by_the_post_route(tree, live, path):
    status, body = call(live, "POST", path, {"text": SECRET, "sha256": "0" * 64})
    assert (status, body) == (403, {"error": "path refused"})
    assert sorted(p.name for p in tree.outside.iterdir()) == ["secret-manual-tests.md"]


def test_the_write_is_atomic_when_the_replace_fails(tree, live, exports, monkeypatch):
    def broken(src, dst):
        raise OSError("disk full")
    monkeypatch.setattr(os, "replace", broken)
    monkeypatch.setattr(os, "link", broken)       # a new twin is linked into place (exclusive create)
    status, body = call(live, "POST", url(BATTERY, "/reviewed"), {"text": exports[BATTERY]["text"], "sha256": sha(BATTERY)})
    assert status == 500 and "disk full" in body["error"]
    assert not twin(tree).exists()
    assert sorted(p.name for p in (tree.testing / DAY).iterdir()) == sorted(
        n for n in fixture_names() if "_reviewed" not in n)                          # no temp file left either


def test_two_send_backs_racing_for_a_new_twin_the_second_gets_409(tree, live, exports, monkeypatch):
    """F13: both requests pass the existing-twin check; the first to create the file wins, and the
    second must not replace it. The race is made deterministic: the other Send back's twin lands
    between this request's check and its write."""
    winner = raw(BATTERY).replace("- [ ] **A1.", "- [x] **A1.", 1)
    real = reviewed.write_atomic

    def other_send_back_lands_first(path, text, mode, exclusive=False):
        real(path, winner, mode, exclusive=True)
        real(path, text, mode, exclusive=exclusive)
    monkeypatch.setattr(reviewed, "write_atomic", other_send_back_lands_first)
    status, body = call(live, "POST", url(BATTERY, "/reviewed"), {"text": exports[BATTERY]["text"], "overwrite": False, "sha256": sha(BATTERY)})
    assert (status, body) == (409, {"error": "reviewed twin exists", "path_rel": f"testing/{DAY}/{twin(tree).name}"})
    assert twin(tree).read_text() == winner
    assert [p.name for p in (tree.testing / DAY).iterdir() if p.name.startswith(".")] == []   # the loser's temp file is gone


def test_write_atomic_exclusive_refuses_an_existing_file(tmp_path):
    target = tmp_path / "x_reviewed.md"
    target.write_text("first")
    with pytest.raises(FileExistsError):
        reviewed.write_atomic(target, "second", 0o644, exclusive=True)
    assert target.read_text() == "first"
    assert sorted(p.name for p in tmp_path.iterdir()) == ["x_reviewed.md"]
    reviewed.write_atomic(tmp_path / "y_reviewed.md", "new", 0o644, exclusive=True)
    assert (tmp_path / "y_reviewed.md").read_text() == "new"


def test_a_bad_body_is_400(tree, live):
    for body in (None, ["x"], {"overwrite": True}, {"text": 3, "sha256": sha(BATTERY)},
                 {"text": "x", "overwrite": "yes", "sha256": sha(BATTERY)}, {"text": "x"}, {"text": "x", "sha256": 5}):
        assert call(live, "POST", url(BATTERY, "/reviewed"), body)[0] == 400, body


def test_a_foreign_origin_cannot_write_marks_or_send_back(tree, live, exports):
    evil = {"Origin": "http://evil.example"}
    assert live.request("PUT", url(BATTERY, "/marks"), headers=evil,
                        body=json.dumps({"marks": {}, "sha256": sha(BATTERY), "saved_at": 1}).encode()).status == 403
    assert live.request("POST", url(BATTERY, "/reviewed"), headers=evil,
                        body=json.dumps({"text": exports[BATTERY]["text"], "sha256": sha(BATTERY)}).encode()).status == 403
    assert not twin(tree).exists()
    assert not (live.data_dir / "marks").exists()


# -- marks

def test_marks_put_then_get_round_trip_under_the_tmp_data_folder(tree, live):
    assert call(live, "GET", url(BATTERY, "/marks")) == (200, {"marks": None, "sha256": None, "saved_at": None})
    marks = {"PRE1": {"state": "pass", "seen": "", "fp": "0a1b2c3d4e5f60"}, "A1": {"state": "fail", "seen": "saw ü\nthis", "fp": "f1"},
             "B1": {"state": None, "seen": "kept", "fp": "b1"}}
    sent = {"sha256": sha(BATTERY), "saved_at": 1792204000123, "marks": marks}
    # a whole save gives every mark sent without its own time the body's (DASH-D1-010)
    stored = {**sent, "marks": {k: {**m, "saved_at": 1792204000123} for k, m in marks.items()}}
    assert call(live, "PUT", url(BATTERY, "/marks"), sent) == (200, stored)
    assert call(live, "GET", url(BATTERY, "/marks")) == (200, stored)
    file = live.data_dir / "marks" / "alpha" / DAY / (BATTERY + ".json")
    assert json.loads(file.read_text(encoding="utf-8")) == stored
    assert sorted(p.name for p in file.parent.iterdir()) == [file.name]             # written atomically, no temp left
    empty = {"marks": {}, "sha256": sha(BATTERY), "saved_at": 1792204000999}
    assert call(live, "PUT", url(BATTERY, "/marks"), empty) == (200, empty)
    assert call(live, "GET", url(BATTERY, "/marks")) == (200, empty)                # empty is not "no marks file"
    assert not twin(tree).exists() and sorted(p.name for p in (tree.testing / DAY).iterdir() if "_reviewed" in p.name) == []


def test_marks_refuse_a_bad_shape_and_a_path_out_of_the_tree(tree, live):
    h = sha(BATTERY)
    t = {"sha256": h, "saved_at": 5}
    for body in ({}, {"marks": [], **t}, {"marks": {"A1": "pass"}, **t},
                 {"marks": {"A1": {"state": "maybe", "seen": "", "fp": "f"}}, **t},
                 {"marks": {"A1": {"state": "pass", "seen": 3, "fp": "f"}}, **t},
                 {"marks": {"A1": {"state": "pass", "seen": ""}}, **t},                      # no fingerprint
                 {"marks": {"A1": {"state": "pass", "seen": "", "fp": ""}}, **t},
                 {"marks": {}, "sha256": h}, {"marks": {}, "sha256": h, "saved_at": -1},     # saved_at missing or bad
                 {"marks": {}, "sha256": h, "saved_at": "now"}, {"marks": {}, "sha256": h, "saved_at": True},
                 {"marks": {}}, {"marks": {}, "sha256": "abc"}, {"marks": {}, "sha256": h.upper()}):
        assert call(live, "PUT", url(BATTERY, "/marks"), body)[0] == 400, body
    out = f"/api/checklists/alpha/{DAY}/" + quote("../../../outside/secret-manual-tests.md", safe="") + "/marks"
    assert call(live, "PUT", out, {"marks": {}, **t}) == (403, {"error": "path refused"})
    assert call(live, "GET", out) == (403, {"error": "path refused"})
    assert call(live, "GET", url("09-2026-10-16_none-manual-tests.md", "/marks"))[0] == 404
    assert not (live.data_dir / "marks").exists()


def test_a_send_back_with_a_stale_hash_gets_409_and_writes_nothing(tree, live, exports):
    """R-D10: the checklist was corrected on disk after the page loaded it."""
    stale = sha(BATTERY)
    path = tree.testing / DAY / BATTERY
    path.write_bytes(path.read_bytes().replace(b"scratch folder", b"scratch drawer", 1))
    now = hashlib.sha256(path.read_bytes()).hexdigest()
    status, body = call(live, "POST", url(BATTERY, "/reviewed"), {"text": exports[BATTERY]["text"], "sha256": stale})
    assert (status, body) == (409, {"error": "checklist changed on disk", "sha256": now})
    assert not twin(tree).exists()
    # with the new hash the old text is still refused by the shape check, the last line of defence
    status, body = call(live, "POST", url(BATTERY, "/reviewed"), {"text": exports[BATTERY]["text"], "sha256": now})
    assert (status, body) == (422, {"error": "reviewed text is not the checklist with marks"})
    # and a stale hash comes before the twin-exists question
    twin(tree).write_text("an earlier twin")
    status, body = call(live, "POST", url(BATTERY, "/reviewed"), {"text": exports[BATTERY]["text"], "sha256": stale})
    assert (status, body["error"]) == (409, "checklist changed on disk")
    assert twin(tree).read_text() == "an earlier twin"


def test_a_marks_file_from_before_fingerprints_reads_with_no_hash(tree, live):
    file = live.data_dir / "marks" / "alpha" / DAY / (BATTERY + ".json")
    file.parent.mkdir(parents=True)
    file.write_text('{"A1": {"state": "pass", "seen": ""}}')
    assert call(live, "GET", url(BATTERY, "/marks")) == (200, {"marks": {"A1": {"state": "pass", "seen": ""}}, "sha256": None,
                                                               "saved_at": None})


def test_a_mark_keeps_the_issue_logged_from_its_step(tree, live):
    """DASH-D1-009: a failed step's mark carries the ticket id of the issue logged from it; a null
    issue is no link and is not stored, so a mark without one reads back exactly as before."""
    marks = {"A1": {"state": "fail", "seen": "it broke", "fp": "f1", "issue": "DASH-D1-009"},
             "A2": {"state": "fail", "seen": "", "fp": "f2", "issue": "SHOP-122"},
             "A3": {"state": "fail", "seen": "", "fp": "f3", "issue": None},
             "A4": {"state": "pass", "seen": "", "fp": "f4"}}
    body = {"marks": marks, "sha256": sha(BATTERY), "saved_at": 1000}
    stored = {**body, "marks": {k: {**m, "saved_at": 1000} for k, m in {**marks, "A3": {"state": "fail", "seen": "", "fp": "f3"}}.items()}}
    assert call(live, "PUT", url(BATTERY, "/marks"), body) == (200, stored)
    assert call(live, "GET", url(BATTERY, "/marks")) == (200, stored)
    file = live.data_dir / "marks" / "alpha" / DAY / (BATTERY + ".json")
    assert json.loads(file.read_text(encoding="utf-8"))["marks"]["A1"]["issue"] == "DASH-D1-009"


@pytest.mark.parametrize("issue", ["", "dash-d1-009", "DASH", "DASH-D1-", "DASH-D1-009 ", "../x", "DASH-D1-009\n", 9,
                                   ["DASH-D1-009"], {"id": "DASH-D1-009"}, True])
def test_a_mark_issue_that_is_not_a_ticket_id_is_400_and_writes_nothing(tree, live, issue):
    body = {"marks": {"A1": {"state": "fail", "seen": "", "fp": "f1", "issue": issue}}, "sha256": sha(BATTERY), "saved_at": 1000}
    status, answer = call(live, "PUT", url(BATTERY, "/marks"), body)
    assert (status, answer) == (400, {"error": "mark 'A1': issue must be a ticket id (e.g. DASH-D1-009) or null"})
    assert not (live.data_dir / "marks").exists()


def test_a_mark_keeps_the_finding_added_from_its_step(tree, live):
    """DASH-D1-009 F29 (R-D51): Add finding's mark carries the ticket and the finding's number; a null
    finding is none and is not stored; a merge keeps it; marks without one (issues logged before) stay valid."""
    marks = {"A1": {"state": "fail", "seen": "it broke", "fp": "f1", "issue": "DASH-D1-043", "finding": 3},
             "A2": {"state": "fail", "seen": "", "fp": "f2", "issue": "DASH-D1-050", "finding": None},
             "A3": {"state": "fail", "seen": "", "fp": "f3", "issue": "DASH-D1-051"}}
    body = {"marks": marks, "sha256": sha(BATTERY), "saved_at": 1000}
    got = call(live, "PUT", url(BATTERY, "/marks"), body)
    assert got[0] == 200, got
    assert got[1]["marks"] == {"A1": {**marks["A1"], "saved_at": 1000},
                               "A2": {"state": "fail", "seen": "", "fp": "f2", "issue": "DASH-D1-050", "saved_at": 1000},
                               "A3": {**marks["A3"], "saved_at": 1000}}
    merged = call(live, "PUT", url(BATTERY, "/marks"), {"marks": {"A2": {**marks["A2"], "finding": 1, "saved_at": 2000}},
                                                        "sha256": sha(BATTERY), "saved_at": 2000, "merge": True})
    assert merged[1]["marks"]["A2"]["finding"] == 1 and merged[1]["marks"]["A1"]["finding"] == 3
    assert call(live, "GET", url(BATTERY, "/marks"))[1]["marks"]["A1"]["finding"] == 3


@pytest.mark.parametrize("finding", [0, -1, 1.5, "1", True, [1]])
def test_a_mark_finding_that_is_not_a_finding_number_is_400_and_writes_nothing(tree, live, finding):
    body = {"marks": {"A1": {"state": "fail", "seen": "", "fp": "f1", "issue": "DASH-D1-043", "finding": finding}},
            "sha256": sha(BATTERY), "saved_at": 1000}
    assert call(live, "PUT", url(BATTERY, "/marks"), body) == (
        400, {"error": "mark 'A1': finding must be a finding number (1 or more) or null"})
    assert not (live.data_dir / "marks").exists()


def test_a_mark_finding_without_its_issue_is_400(tree, live):
    body = {"marks": {"A1": {"state": "fail", "seen": "", "fp": "f1", "finding": 2}}, "sha256": sha(BATTERY), "saved_at": 1000}
    assert call(live, "PUT", url(BATTERY, "/marks"), body) == (400, {"error": "mark 'A1': finding needs the issue it was added to"})
    assert not (live.data_dir / "marks").exists()


def test_marks_keep_the_time_of_their_change_so_a_newer_draft_can_win(tree, live):
    """F6: the saved_at the browser sent is stored and read back; the browser compares it with its
    local draft of a save that may not have landed."""
    first = {"marks": {"A1": {"state": "pass", "seen": "", "fp": "f1"}}, "sha256": sha(BATTERY), "saved_at": 1000}
    assert call(live, "PUT", url(BATTERY, "/marks"), first)[0] == 200
    assert call(live, "GET", url(BATTERY, "/marks"))[1]["saved_at"] == 1000
    later = {**first, "saved_at": 2500}
    stored = {**later, "marks": {"A1": {"state": "pass", "seen": "", "fp": "f1", "saved_at": 2500}}}
    assert call(live, "PUT", url(BATTERY, "/marks"), later) == (200, stored)
    assert call(live, "GET", url(BATTERY, "/marks")) == (200, stored)


def test_the_file_route_hashes_the_same_bytes_it_serves(tree, live, monkeypatch):
    """F7: one read of the checklist, so its sha256 always belongs to the text served. The read is
    counted, and a write between two reads would show as a second read of a changed file."""
    target = (tree.testing / DAY / BATTERY).resolve()
    reads = []
    real = Path.read_bytes

    def counting(self):
        data = real(self)
        if self == target:
            reads.append(data)
            target.write_bytes(data + b"\nchanged after the read\n")   # a writer right after each read
        return data
    monkeypatch.setattr(Path, "read_bytes", counting)
    status, body = call(live, "GET", url(BATTERY))
    assert status == 200 and len(reads) == 1
    assert body["text"] == reads[0].decode("utf-8")
    assert body["sha256"] == hashlib.sha256(reads[0]).hexdigest()


def test_an_older_save_never_overwrites_newer_marks(tree, live):
    """F10: two saves that cross on the threaded server; the one of the older change gets 409."""
    def body(at, seen):
        return {"marks": {"A1": {"state": "pass", "seen": seen, "fp": "f1"}}, "sha256": sha(BATTERY), "saved_at": at}
    assert call(live, "PUT", url(BATTERY, "/marks"), body(2000, "newer"))[0] == 200
    assert call(live, "PUT", url(BATTERY, "/marks"), body(1500, "older")) == (409, {"error": "newer marks already saved",
                                                                                   "saved_at": 2000})
    got = call(live, "GET", url(BATTERY, "/marks"))
    assert (got[0], got[1]["saved_at"], got[1]["marks"]["A1"]["seen"]) == (200, 2000, "newer")
    assert call(live, "PUT", url(BATTERY, "/marks"), body(2000, "same change, sent again"))[0] == 200   # equal time is allowed
    assert call(live, "PUT", url(BATTERY, "/marks"), body(2001, "later"))[0] == 200
    assert call(live, "GET", url(BATTERY, "/marks"))[1]["saved_at"] == 2001


def test_concurrent_saves_leave_the_newest_marks(tree, live):
    """F10: under the per-file lock, many PUTs in parallel in any order end with the newest on disk."""
    import random
    import threading
    times = list(range(1000, 1040))
    random.Random(7).shuffle(times)
    results = []
    start = threading.Barrier(4)

    def worker(chunk):   # 4 connections at a time: the test server's listen backlog is 5
        start.wait()
        for at in chunk:
            body = {"marks": {"A1": {"state": "pass", "seen": str(at), "fp": "f1"}}, "sha256": sha(BATTERY), "saved_at": at}
            results.append(call(live, "PUT", url(BATTERY, "/marks"), body)[0])
    threads = [threading.Thread(target=worker, args=(times[k::4],)) for k in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert len(results) == 40 and set(results) <= {200, 409} and 409 in results
    got = call(live, "GET", url(BATTERY, "/marks"))[1]
    assert (got["saved_at"], got["marks"]["A1"]["seen"]) == (1039, "1039")


# -- the per-step merge (DASH-D1-010): two writers of one checklist's marks never overwrite each
# other's steps; each step keeps its newest change

def marks_file(live) -> Path:
    return live.data_dir / "marks" / "alpha" / DAY / (BATTERY + ".json")


def merge(live, at, **steps):
    """A merge PUT of `steps` ({id: (state, seen, saved_at)}) with body saved_at `at`."""
    marks = {k: {"state": st, "seen": seen, "fp": "f" + k, "saved_at": t} for k, (st, seen, t) in steps.items()}
    return call(live, "PUT", url(BATTERY, "/marks"), {"marks": marks, "sha256": sha(BATTERY), "saved_at": at, "merge": True})


def stored_marks(live) -> dict:
    return json.loads(marks_file(live).read_text(encoding="utf-8"))


def test_passes_now_survives_a_later_save_of_another_step_by_a_tab_opened_before_it(tree, live):
    """The finding: tab A loaded A2 as fail; Verify's Passes now sends A2 alone; tab A then saves A1.
    A2 stays pass in the file, and the answer tab A gets shows it, so the tab can adopt it."""
    assert merge(live, 1000, A1=(None, "", 1000), A2=("fail", "it broke", 1000))[0] == 200
    status, body = merge(live, 2000, A2=("pass", "it broke", 2000))            # Passes now
    assert status == 200 and body["marks"]["A1"]["saved_at"] == 1000
    status, body = merge(live, 3000, A1=("pass", "", 3000))                    # tab A's next save
    assert status == 200
    assert body["marks"]["A2"] == {"state": "pass", "seen": "it broke", "fp": "fA2", "saved_at": 2000}
    assert body["marks"]["A1"] == {"state": "pass", "seen": "", "fp": "fA1", "saved_at": 3000}
    assert stored_marks(live) == body and body["saved_at"] == 3000
    # tab A still holding A2 as fail from before, sent again with its old time, does not undo it
    status, body = merge(live, 3500, A1=("pass", "", 3000), A2=("fail", "it broke", 1000))
    assert status == 200 and stored_marks(live)["marks"]["A2"]["state"] == "pass"


def test_a_merged_mark_with_no_state_keeps_its_evidence_and_an_emptied_box_keeps_no_text(tree, live):
    """Typing on an unmarked step saves {state: null, seen} (R-D40); emptying the box saves seen ""."""
    status, body = merge(live, 1000, A1=(None, "noted 42", 1000))
    assert status == 200 and body["marks"]["A1"] == {"state": None, "seen": "noted 42", "fp": "fA1", "saved_at": 1000}
    assert call(live, "GET", url(BATTERY, "/marks"))[1]["marks"]["A1"] == body["marks"]["A1"]
    assert merge(live, 2000, A1=(None, "", 2000))[0] == 200
    assert stored_marks(live)["marks"]["A1"] == {"state": None, "seen": "", "fp": "fA1", "saved_at": 2000}


def test_two_writers_of_different_steps_keep_both(tree, live):
    assert merge(live, 1000, A1=("pass", "tab one", 1000))[0] == 200
    assert merge(live, 900, B1=("fail", "tab two", 900))[0] == 200             # an earlier clock: still kept
    got = call(live, "GET", url(BATTERY, "/marks"))[1]
    assert {k: (m["state"], m["seen"], m["saved_at"]) for k, m in got["marks"].items()} == {
        "A1": ("pass", "tab one", 1000), "B1": ("fail", "tab two", 900)}
    assert got["saved_at"] == 1000                                             # the file's newest


@pytest.mark.parametrize("order", ["older first", "newer first"])
def test_the_same_step_written_by_two_writers_keeps_the_newer(tree, live, order):
    older, newer = ("fail", "older", 1000), ("pass", "newer", 2000)
    for at, step in ((1000, older), (2000, newer)) if order == "older first" else ((2000, newer), (1000, older)):
        status, body = merge(live, at, A1=step)
        assert status == 200                                                    # an older step is left out, not an error
    assert body["marks"]["A1"]["seen"] == "newer" and stored_marks(live)["marks"]["A1"]["seen"] == "newer"
    assert merge(live, 2000, A1=("pass", "sent again", 2000))[0] == 200          # equal time is allowed
    assert stored_marks(live)["marks"]["A1"]["seen"] == "sent again"


def test_an_old_file_without_per_step_times_reads_as_the_files_saved_at_and_is_not_rewritten(tree, live):
    file = marks_file(live)
    file.parent.mkdir(parents=True)
    file.write_text(json.dumps({"sha256": sha(BATTERY), "saved_at": 5000, "marks": {
        "A1": {"state": "fail", "seen": "x", "fp": "fA1"}, "A2": {"state": "pass", "seen": "", "fp": "fA2"}}}))
    before = file.read_bytes()
    status, got = call(live, "GET", url(BATTERY, "/marks"))
    assert status == 200 and {k: m["saved_at"] for k, m in got["marks"].items()} == {"A1": 5000, "A2": 5000}
    assert file.read_bytes() == before                                          # reading never adds the field
    # a merge onto it: a step older than the file's time loses, the untouched step keeps the file's time
    assert merge(live, 6000, A1=("pass", "", 4000), B1=("pass", "", 6000))[0] == 200
    after = stored_marks(live)
    assert {k: (m["state"], m["saved_at"]) for k, m in after["marks"].items()} == {
        "A1": ("fail", 5000), "A2": ("pass", 5000), "B1": ("pass", 6000)}
    assert after["saved_at"] == 6000


def test_a_merge_onto_a_file_without_any_saved_at_or_from_before_fingerprints(tree, live):
    file = marks_file(live)
    file.parent.mkdir(parents=True)
    file.write_text(json.dumps({"sha256": None, "marks": {"A2": {"state": "pass", "seen": "", "fp": "fA2"}}}))
    assert call(live, "GET", url(BATTERY, "/marks"))[1]["marks"]["A2"]["saved_at"] == 0
    assert merge(live, 10, A1=("pass", "", 10))[0] == 200
    assert {k: m["saved_at"] for k, m in stored_marks(live)["marks"].items()} == {"A2": 0, "A1": 10}
    file.write_text('{"A1": {"state": "pass", "seen": ""}}')                   # before fingerprints: no fp, dropped anyway
    status, body = merge(live, 20, B1=("fail", "", 20))
    assert status == 200 and list(body["marks"]) == ["B1"]


def test_a_whole_save_older_than_the_files_newest_is_still_refused_after_merges(tree, live):
    assert merge(live, 3000, A1=("pass", "", 3000))[0] == 200
    whole = {"marks": {"A1": {"state": "fail", "seen": "stale tab", "fp": "fA1"}}, "sha256": sha(BATTERY), "saved_at": 2000}
    assert call(live, "PUT", url(BATTERY, "/marks"), whole) == (409, {"error": "newer marks already saved", "saved_at": 3000})
    assert stored_marks(live)["marks"]["A1"]["state"] == "pass"


def test_a_merge_refuses_a_bad_flag_or_step_time_and_a_completed_checklist(tree, live):
    h = sha(BATTERY)
    good = {"A1": {"state": "pass", "seen": "", "fp": "f1", "saved_at": 5}}
    for body in ({"marks": good, "sha256": h, "saved_at": 5, "merge": "yes"},
                 {"marks": good, "sha256": h, "saved_at": 5, "merge": 1},
                 {"marks": {"A1": {**good["A1"], "saved_at": -1}}, "sha256": h, "saved_at": 5, "merge": True},
                 {"marks": {"A1": {**good["A1"], "saved_at": "now"}}, "sha256": h, "saved_at": 5, "merge": True},
                 {"marks": {"A1": {**good["A1"], "saved_at": True}}, "sha256": h, "saved_at": 5, "merge": True},
                 {"marks": {"A1": {**good["A1"], "saved_at": None}}, "sha256": h, "saved_at": 5, "merge": True}):
        assert call(live, "PUT", url(BATTERY, "/marks"), body)[0] == 400, body
    assert not (live.data_dir / "marks").exists()
    status, _ = call(live, "PUT", url(COMPLETED, "/marks", day=DONE_DAY), {"marks": {}, "sha256": sha(COMPLETED), "saved_at": 1, "merge": True})
    assert status == 403


def test_concurrent_merges_of_different_steps_all_land(tree, live):
    import threading
    start = threading.Barrier(4)
    results = []

    def worker(k):
        start.wait()
        for n in range(5):
            results.append(merge(live, 1000 + n, **{f"S{k}{n}": ("pass", "", 1000 + n)})[0])
    threads = [threading.Thread(target=worker, args=(k,)) for k in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert results == [200] * 20
    assert sorted(stored_marks(live)["marks"]) == sorted(f"S{k}{n}" for k in range(4) for n in range(5))
