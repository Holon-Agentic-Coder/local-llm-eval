import re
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


def direct_dependencies():
    yield from PYPROJECT["project"]["dependencies"]
    for group in PYPROJECT.get("dependency-groups", {}).values():
        yield from group
    yield from PYPROJECT.get("build-system", {}).get("requires", [])


def test_every_direct_dependency_is_pinned_exactly():
    unpinned = [
        requirement
        for requirement in direct_dependencies()
        if re.fullmatch(r"[A-Za-z0-9._-]+(\[[A-Za-z0-9,._-]+\])?==[0-9][A-Za-z0-9.+!-]*", requirement) is None
    ]
    assert unpinned == []
