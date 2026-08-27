"""Re-export vet_leads' INPUT_STARVED for the ETL tests.

vet_leads lives in platform/bulk and imports the engine at module scope; the
ETL test suite only needs the one constant, and reaching across packages with
sys.path surgery in a test is how import order becomes load-bearing.
"""
from __future__ import annotations
import ast, os

_SRC = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                    "bulk", "vet_leads.py")


def _literal(name: str):
    tree = ast.parse(open(_SRC, encoding="utf-8").read())
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
                getattr(t, "id", None) == name for t in node.targets):
            return ast.literal_eval(node.value)
    raise KeyError(f"{name} not found in {_SRC}")


INPUT_STARVED = _literal("INPUT_STARVED")
WATER_ASSUMED = _literal("WATER_ASSUMED")
FLOOD_GATE = _literal("FLOOD_GATE")
ACCESS_GATE = _literal("ACCESS_GATE")
