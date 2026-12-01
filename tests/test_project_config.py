import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PYPROJECT = tomllib.loads((ROOT / "pyproject.toml").read_text())


def test_python_version_file_matches_requires_python():
    pinned = (ROOT / ".python-version").read_text().strip()
    assert PYPROJECT["project"]["requires-python"] == f"=={pinned}.*"


def test_integration_test_marker_is_registered(pytestconfig):
    registered = {line.split(":", 1)[0] for line in pytestconfig.getini("markers")}
    assert "integration_test" in registered


def test_hosted_runs_exclude_integration_tests_by_default():
    assert "not integration_test" in PYPROJECT["tool"]["pytest"]["ini_options"]["addopts"]
