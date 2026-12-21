"""The dashboard server tests: a package, so its conftest imports as server.tests.conftest and never shadows the
brain's tests/conftest.py when one pytest run collects both (SIMP-D2-241)."""
