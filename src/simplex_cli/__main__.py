"""`python -m simplex_cli` entry point (the venv's python: `venv/bin/python -m simplex_cli`,
on Windows `venv/Scripts/python.exe -m simplex_cli`, where the requirements live); also works
via direct path invocation (`venv/Scripts/python.exe src/simplex_cli/__main__.py`)."""
import sys
from pathlib import Path

try:
    from .cli import main
except ImportError:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from simplex_cli.cli import main

sys.exit(main())
