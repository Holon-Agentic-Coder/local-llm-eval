import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

BUDGET_SPEC = importlib.util.spec_from_file_location(
    "check_ci_runtime_budget", ROOT / "scripts" / "check_ci_runtime_budget.py"
)
assert BUDGET_SPEC and BUDGET_SPEC.loader
budget_mod = importlib.util.module_from_spec(BUDGET_SPEC)
BUDGET_SPEC.loader.exec_module(budget_mod)

HARNESS_SPEC = importlib.util.spec_from_file_location(
    "check_no_harness_references", ROOT / "scripts" / "check_no_harness_references.py"
)
assert HARNESS_SPEC and HARNESS_SPEC.loader
harness_mod = importlib.util.module_from_spec(HARNESS_SPEC)
HARNESS_SPEC.loader.exec_module(harness_mod)


def test_repository_has_no_harness_references():
    assert harness_mod.main([str(ROOT)]) == 0


def test_harness_reference_patterns_reject_planted_leaks():
    assert harness_mod.find_harness_references("see todo/notes.md\n", "docs/x.md")
    assert harness_mod.find_harness_references("check .subagent/flows\n", "scripts/x.py")
    assert harness_mod.find_harness_references("tracks bean 0042\n", "docs/x.md")


def test_ci_runtime_budget_warns_or_fails_past_ceiling(capsys):
    assert budget_mod.check_budget(100.0, 200.0, 180.0, warn_only=True) == 0
    assert budget_mod.check_budget(100.0, 300.0, 180.0, warn_only=True) == 0
    assert "::warning::" in capsys.readouterr().out
    assert budget_mod.check_budget(100.0, 300.0, 180.0, warn_only=False) == 1
