"""steps.py <checklist.md> : every step as the dashboard runner names it - id, line, title.

The ids are the keys a results file uses. Run with simplex_mind's venv python from anywhere.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from server.checklist_steps import steps  # noqa: E402

text = Path(sys.argv[1]).read_text(encoding="utf-8")
for s in steps(text):
    print(f"{s['id']:<6} L{s['line'] + 1:<5} {s['title'][:110]}")
