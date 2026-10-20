"""Demo project hook for checklist 04 of 2026-10-20 (SIMP-D2-177): standard library only."""
import json
import sys

d = json.load(sys.stdin)
ev = d["event"]
if ev == "session_start":
    print(json.dumps({"context": "RELAY DEMO: the demo project's session_start command ran.",
                      "marker": "[relay-demo: session_start ran]"}))
elif ev == "before_tool":
    if "relay-demo-block" in str(d.get("tool", {}).get("input", {}).get("command", "")):
        print(json.dumps({"block": True,
                          "reason": "relay demo: this shell command is blocked by the demo project",
                          "marker": "[relay-demo: blocked a shell command]"}))
elif ev == "stop" and not d.get("repeat"):
    print(json.dumps({"block": True,
                      "reason": "relay demo: before you finish, reply with the single word banana",
                      "marker": "[relay-demo: stop blocked once]"}))
