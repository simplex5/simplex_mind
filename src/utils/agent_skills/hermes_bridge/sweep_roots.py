"""The file sweep's Hermes roots (SIMP-D1-271, SIMP-D1-319).

file_sweep.py keeps its graph plus one seam line under its Graph class:
`Graph = ...hermes_graph(Graph)`. Only a file tracked in the scanned checkout
becomes a root, so a checkout without Hermes files is judged as before.

Everything else is reached from these by the sweep's own edges (bridge.py and the
helpers by the adapters' imports). Listed because no edge leads there: the modules a
seam loads with `__import__("<name>")`, a string the scan does not read as an import.
"""
from . import wiring

BRIDGE = wiring.ADAPTER_DIR.as_posix()
SEAM_MODULES = (f"{BRIDGE}/doctor_checks.py", f"{BRIDGE}/sweep_roots.py",
                "src/utils/agent_skills/conversation/hermes_cli.py")
CODE_ROOTS = ("scripts/hermes_setup.py", "scripts/hermes_roles.py", *SEAM_MODULES)
CODE_DIRS = (wiring.PLUGIN_DIR.as_posix(), wiring.WIDGET_DIR.as_posix())
DOC_DIRS = (".hermes/skills",)
ROLE_DIR = ".hermes/agents"


def _inside(path: str, folder: str) -> bool:
    return path.startswith(folder + "/")


def hermes_graph(graph):
    """file_sweep.Graph with the Hermes roots added to develop's."""

    class HermesGraph(graph):

        def code_roots(self) -> list:
            named = {f"{BRIDGE}/{h.adapter}" for h in wiring.HOOKS} | set(CODE_ROOTS)
            return super().code_roots() + [f for f in self.files
                                           if f in named or any(_inside(f, d) for d in CODE_DIRS)]

        def doc_roots(self) -> list:
            return super().doc_roots() + [
                f for f in self.files if any(_inside(f, d) for d in DOC_DIRS)
                or (f.rpartition("/")[0] == ROLE_DIR and f.endswith(".md"))]

    return HermesGraph
