import importlib.util
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "check_self_explaining_code.py"
SPEC = importlib.util.spec_from_file_location("check_self_explaining_code", SCRIPT)
assert SPEC and SPEC.loader
checker = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(checker)


def test_python_docstrings_are_rejected(tmp_path):
    path = tmp_path / "sample.py"
    path.write_text('"""Module docstring."""\n\ndef f():\n    """Fn docstring."""\n    return 1\n', encoding="utf-8")
    violations = checker.check_file(path)
    assert len(violations) == 2
    assert all("docstring" in v for v in violations)


def test_python_explanatory_comments_are_rejected_and_why_and_directives_pass(tmp_path):
    path = tmp_path / "sample.py"
    path.write_text(
        "#!/usr/bin/env python3\n"
        "# why: multi-line reason\n"
        "# continues here.\n"
        "x = 1  # noqa: E501\n"
        "y = 2  # type: ignore\n"
        "z = 3  # explanatory comment\n",
        encoding="utf-8",
    )
    violations = checker.check_file(path)
    assert len(violations) == 1
    assert "explanatory comment" in violations[0]


def test_yaml_toml_and_tf_comments_are_checked(tmp_path):
    yml = tmp_path / "workflow.yml"
    yml.write_text("name: CI\n# why: keep sha\n# continuation\non: push\n# bad comment\n", encoding="utf-8")
    assert len(checker.check_file(yml)) == 1

    toml = tmp_path / "config.toml"
    toml.write_text('key = "not # a comment"\n# shellcheck disable=SC2086\n', encoding="utf-8")
    assert checker.check_file(toml) == []

    tf = tmp_path / "main.tf"
    tf.write_text('resource "x" "y" {\n  # bad tf comment\n}\n', encoding="utf-8")
    assert len(checker.check_file(tf)) == 1


def test_repository_tree_passes():
    assert checker.main([]) == 0
