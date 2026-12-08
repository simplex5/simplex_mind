"""apply_marks.py <results.json> [--dry-run] : put an agent's step results into the live runner's marks (first used for DASH-D1-068).

Superseded by `simplex checklist marks` (the brain's checklist-pass skill) since the dashboard moved into simplex_mind
(SIMP-D2-241); kept working: the checklists it marks are now the brain's testing/, under the project simplex_mind.

results.json: {"checklist": "<abs path of the *-manual-tests.md>",
               "steps": {"A1": {"state": "pass" | "fail" | null, "seen": "[agent] ..."}, ...}}

- Each mark gets the step's fingerprint (server.checklist_steps), so the runner shows it on that step only.
- A step the user already marked (any state, or any evidence) is never touched; it is reported as kept.
- A null state with empty seen is skipped (the step stays blank for the user).
- Sent through the live server's PUT .../marks with merge true when it answers on 4317, so an open
  runner tab picks the marks up; otherwise the marks file is written in the same shape.
"""
import hashlib
import json
import os
import sys
import time
import urllib.request
from pathlib import Path

DS = Path(__file__).resolve().parents[2]
BR = DS.parent
sys.path.insert(0, str(DS))
from server.checklist_steps import steps  # noqa: E402

args = [a for a in sys.argv[1:] if not a.startswith("--")]
dry = "--dry-run" in sys.argv
res = json.loads(Path(args[0]).read_text(encoding="utf-8"))
cl = Path(res["checklist"]).resolve()
data = cl.read_bytes()
sha = hashlib.sha256(data).hexdigest()
fps = {s["id"]: s["fp"] for s in steps(data.decode("utf-8"))}
rel = cl.relative_to(BR / "testing")
date, name = rel.parts[0], rel.parts[1]
marks_file = DS / "data" / "marks" / "simplex_mind" / date / f"{name}.json"
existing = {}
if marks_file.exists():
    stored = json.loads(marks_file.read_text(encoding="utf-8"))
    existing = stored.get("marks") or {}

now = int(time.time() * 1000)
out, kept, unknown, skipped = {}, [], [], []
for sid, r in res["steps"].items():
    if sid not in fps:
        unknown.append(sid)
        continue
    old = existing.get(sid)
    if old and old.get("fp") == fps[sid] and (old.get("state") or old.get("seen")) and not str(old.get("seen", "")).startswith("[agent]"):
        kept.append(sid)
        continue
    state, seen = r.get("state"), (r.get("seen") or "").strip()
    if state not in ("pass", "fail", None):
        unknown.append(f"{sid}(bad state {state!r})")
        continue
    if state is None and not seen:
        skipped.append(sid)
        continue
    out[sid] = {"state": state, "seen": seen, "fp": fps[sid], "saved_at": now}

counts = {k: sum(1 for m in out.values() if m["state"] == k) for k in ("pass", "fail")}
counts["note_only"] = sum(1 for m in out.values() if m["state"] is None)
print(f"{name}: {len(fps)} steps; writing pass {counts['pass']}, fail {counts['fail']}, note-only {counts['note_only']}; "
      f"blank for user {len(skipped) + len(set(fps) - set(res['steps']))}; user marks kept {kept}; unknown ids {unknown}")
if dry or not out:
    sys.exit(0)

token = (DS / "data" / "token").read_text().strip()
body = json.dumps({"marks": out, "sha256": sha, "saved_at": now, "merge": True}).encode()
port = os.environ.get("SIMPLEX_DASHBOARD_PORT", "4317")
url = f"http://127.0.0.1:{port}/api/checklists/simplex_mind/{date}/{name}/marks"
try:
    req = urllib.request.Request(url, data=body, method="PUT", headers={"X-SM-Token": token, "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=10) as r:
        print("  sent through the live server:", r.status)
except OSError as exc:
    print("  live server not answering (", exc, "): writing the marks file directly")
    merged = dict(existing)
    merged.update(out)
    marks_file.parent.mkdir(parents=True, exist_ok=True)
    tmp = marks_file.with_suffix(".tmp")
    tmp.write_text(json.dumps({"sha256": sha, "saved_at": now, "marks": merged}, indent=1), encoding="utf-8")
    tmp.replace(marks_file)
