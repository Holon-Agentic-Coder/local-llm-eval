import os
import subprocess
import sys
from pathlib import Path

GATE = Path(__file__).resolve().parent.parent / "plan_gate.py"
FIXTURES = Path(__file__).resolve().parent / "fixtures"
LIVE_LABELS = FIXTURES / "live_labels.txt"
PASSED = 0
REJECTED = 1
PASSED_WITH_DRIFT = 2


def run_gate(*arguments, allow=""):
    environment = {**os.environ, "ALLOW_LABEL_DELETIONS": allow}
    return subprocess.run(
        [sys.executable, "-I", str(GATE), *map(str, arguments)],
        check=False,
        capture_output=True,
        text=True,
        env=environment,
    )


def test_import_only_plan_reports_no_drift():
    result = run_gate(FIXTURES / "plan_no_drift.json", LIVE_LABELS)
    assert result.returncode == PASSED, result.stderr
    assert "No drift" in result.stdout


def test_drifted_plan_passes_and_names_each_change():
    result = run_gate(FIXTURES / "plan_benign.json", LIVE_LABELS)
    assert result.returncode == PASSED_WITH_DRIFT, result.stderr
    assert "github_repository.this: update" in result.stdout
    assert "github_repository_ruleset.main" not in result.stdout
    assert "github_issue_labels.this" not in result.stdout


def test_rename_is_rejected():
    result = run_gate(FIXTURES / "plan_rename.json", LIVE_LABELS)
    assert result.returncode == REJECTED
    assert "renaming local-llm-eval to local-llm-renamed" in result.stderr


def test_replace_is_rejected():
    result = run_gate(FIXTURES / "plan_replace.json", LIVE_LABELS)
    assert result.returncode == REJECTED
    assert "github_repository.this: replacing the repository" in result.stderr


def test_removed_label_is_rejected():
    result = run_gate(FIXTURES / "plan_label_removed.json", LIVE_LABELS)
    assert result.returncode == REJECTED
    assert "undeclared labels would be deleted: wontfix" in result.stderr


def test_ruleset_update_is_rejected():
    result = run_gate(FIXTURES / "plan_ruleset_changed.json", LIVE_LABELS)
    assert result.returncode == REJECTED
    assert "github_repository_ruleset.main: the provider cannot declare code_quality" in result.stderr


def test_label_dropped_from_the_imported_set_is_rejected_without_the_live_list_naming_it(tmp_path):
    live_labels = tmp_path / "live_labels.txt"
    live_labels.write_text(LIVE_LABELS.read_text().replace("wontfix\n", ""))
    result = run_gate(FIXTURES / "plan_label_removed.json", live_labels)
    assert result.returncode == REJECTED
    assert "undeclared labels would be deleted: wontfix" in result.stderr


def test_named_label_deletion_is_allowed():
    result = run_gate(FIXTURES / "plan_label_removed.json", LIVE_LABELS, allow="wontfix")
    assert result.returncode == PASSED_WITH_DRIFT, result.stderr


def test_unimported_label_set_without_live_list_is_rejected():
    result = run_gate(FIXTURES / "plan_labels_unimported.json")
    assert result.returncode == REJECTED
    assert "needs the live label list" in result.stderr


def test_unimported_label_set_is_checked_against_the_live_list(tmp_path):
    live_labels = tmp_path / "live_labels.txt"
    live_labels.write_text(LIVE_LABELS.read_text() + "stray\n")
    result = run_gate(FIXTURES / "plan_labels_unimported.json", live_labels)
    assert result.returncode == REJECTED
    assert "undeclared labels would be deleted: stray" in result.stderr


def test_unparseable_plan_is_rejected(tmp_path):
    plan = tmp_path / "plan.json"
    plan.write_text("not json")
    assert run_gate(plan, LIVE_LABELS).returncode == REJECTED


def test_plan_without_resource_changes_is_rejected(tmp_path):
    plan = tmp_path / "plan.json"
    plan.write_text('{"format_version": "1.2"}')
    assert run_gate(plan, LIVE_LABELS).returncode == REJECTED


def test_unreadable_live_label_list_is_rejected(tmp_path):
    result = run_gate(FIXTURES / "plan_no_drift.json", tmp_path / "missing.txt")
    assert result.returncode == REJECTED
    assert "live label list" in result.stderr


def test_missing_plan_argument_is_rejected():
    result = run_gate()
    assert result.returncode == REJECTED
    assert "usage:" in result.stderr


def test_extra_argument_is_rejected():
    result = run_gate(FIXTURES / "plan_no_drift.json", LIVE_LABELS, LIVE_LABELS)
    assert result.returncode == REJECTED
    assert "usage:" in result.stderr
