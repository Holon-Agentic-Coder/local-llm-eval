import os
import subprocess
import sys
from pathlib import Path

GATE = Path(__file__).resolve().parent.parent / "plan_gate.py"
FIXTURES = Path(__file__).resolve().parent / "fixtures"
LIVE_LABELS = FIXTURES / "live_labels.txt"


def run_gate(*arguments, allow=""):
    environment = {**os.environ, "ALLOW_LABEL_DELETIONS": allow}
    return subprocess.run(
        [sys.executable, "-I", str(GATE), *map(str, arguments)],
        check=False,
        capture_output=True,
        text=True,
        env=environment,
    )


def test_benign_plan_passes():
    result = run_gate(FIXTURES / "plan_benign.json", LIVE_LABELS)
    assert result.returncode == 0, result.stderr


def test_rename_is_rejected():
    result = run_gate(FIXTURES / "plan_rename.json", LIVE_LABELS)
    assert result.returncode == 1
    assert "renaming local-llm-eval to local-llm-renamed" in result.stderr


def test_removed_label_is_rejected_against_the_live_list():
    result = run_gate(FIXTURES / "plan_label_removed.json", LIVE_LABELS)
    assert result.returncode == 1
    assert "undeclared labels would be deleted: wontfix" in result.stderr


def test_named_label_deletion_is_allowed():
    result = run_gate(FIXTURES / "plan_label_removed.json", LIVE_LABELS, allow="wontfix")
    assert result.returncode == 0, result.stderr


def test_label_set_write_without_live_list_is_rejected():
    result = run_gate(FIXTURES / "plan_benign.json")
    assert result.returncode == 1
    assert "needs the live label list" in result.stderr


def test_unparseable_plan_is_rejected(tmp_path):
    plan = tmp_path / "plan.json"
    plan.write_text("not json")
    assert run_gate(plan, LIVE_LABELS).returncode == 1


def test_plan_without_resource_changes_is_rejected(tmp_path):
    plan = tmp_path / "plan.json"
    plan.write_text('{"format_version": "1.2"}')
    assert run_gate(plan, LIVE_LABELS).returncode == 1
