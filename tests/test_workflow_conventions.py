import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WORKFLOWS_DIR = ROOT / ".github" / "workflows"
KEBAB_CASE_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*\.ya?ml$")
PYTHON_VERSION = (ROOT / ".python-version").read_text(encoding="utf-8").strip()


def _workflow_files() -> list[Path]:
    return sorted(path for path in WORKFLOWS_DIR.iterdir() if path.is_file() and path.name != "README.md")


def _check_permissions(text: str, name: str) -> list[str]:
    if not re.search(r"^permissions:\s*(?:\{\}|$)", text, re.MULTILINE):
        return [f"{name}: missing top-level permissions"]
    return []


def _check_timeout(text: str, name: str) -> list[str]:
    if "timeout-minutes:" not in text:
        return [f"{name}: missing timeout-minutes"]
    return []


def _check_python_pin(text: str, name: str) -> list[str]:
    pins = re.findall(r'python-version:\s*"([^"]+)"', text)
    return [f"{name}: python-version {pin!r} != {PYTHON_VERSION!r}" for pin in pins if pin != PYTHON_VERSION]


def _check_concurrency(text: str, name: str) -> list[str]:
    if "pull_request:" not in text:
        return []
    if "concurrency:" not in text or "cancel-in-progress:" not in text:
        return [f"{name}: PR workflow missing concurrency/cancel-in-progress"]
    return []


def _check_unit_workflow(text: str, name: str) -> list[str]:
    if name != "test-unit.yml":
        return []
    problems: list[str] = []
    if "macos-latest" not in text or "ubuntu-latest" in text:
        problems.append(f"{name}: unit tests must run on macos-latest only")
    if '-m "not integration_test"' not in text:
        problems.append(f"{name}: must exclude integration_test via pytest -m")
    return problems


def validate_workflow_text(name: str, text: str) -> list[str]:
    problems: list[str] = []
    if not KEBAB_CASE_RE.match(name):
        problems.append(f"{name}: workflow filename must be kebab-case")
    problems.extend(_check_permissions(text, name))
    problems.extend(_check_timeout(text, name))
    problems.extend(_check_python_pin(text, name))
    problems.extend(_check_concurrency(text, name))
    problems.extend(_check_unit_workflow(text, name))
    return problems


def test_all_workflows_follow_conventions():
    problems: list[str] = []
    for path in _workflow_files():
        problems.extend(validate_workflow_text(path.name, path.read_text(encoding="utf-8")))
    assert problems == []


def test_workflow_rules_reject_violations():
    assert validate_workflow_text("bad_name.yml", "permissions:\n  contents: read\ntimeout-minutes: 5\n")
    assert validate_workflow_text("ok-name.yml", "timeout-minutes: 5\n")
    assert validate_workflow_text("ok-name.yml", "permissions:\n  contents: read\n")
    assert validate_workflow_text(
        "ok-name.yml",
        'permissions:\n  contents: read\ntimeout-minutes: 5\npython-version: "3.12"\n',
    )
    assert validate_workflow_text(
        "ok-name.yml",
        "on:\n  pull_request:\npermissions:\n  contents: read\ntimeout-minutes: 5\n",
    )
    assert validate_workflow_text(
        "test-unit.yml",
        "permissions:\n  contents: read\ntimeout-minutes: 10\nruns-on: ubuntu-latest\n",
    )
