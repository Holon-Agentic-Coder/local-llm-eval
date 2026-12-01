import json
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
CODE_SCANNING = HERE / "code_scanning.json"
SECURITY_AND_ANALYSIS = HERE / "security_and_analysis.json"
NO_DRIFT = 0
FAILED = 1
DRIFT = 2
MODES = ("plan", "apply")


class ApiFailure(Exception):
    pass


def gh_api(arguments, payload=None):
    result = subprocess.run(
        ["gh", "api", *arguments],
        input=json.dumps(payload) if payload is not None else None,
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        raise ApiFailure(f"gh api {' '.join(arguments)} failed: {result.stderr.strip()}")
    return json.loads(result.stdout) if result.stdout.strip() else {}


def residuals(repository):
    return [
        (f"repos/{repository}/code-scanning/default-setup", None, CODE_SCANNING),
        (f"repos/{repository}", "security_and_analysis", SECURITY_AND_ANALYSIS),
    ]


def comparable(field, value):
    return sorted(value or []) if field == "languages" else value


def differences(declared, live):
    return [
        (field, live.get(field), wanted)
        for field, wanted in declared.items()
        if comparable(field, live.get(field)) != comparable(field, wanted)
    ]


def reconcile(endpoint, section, declared, mode, api=gh_api):
    name = f"{endpoint} {section}" if section else endpoint
    response = api([endpoint])
    live = response.get(section) if section else response
    if not isinstance(live, dict):
        raise ApiFailure(f"{name} is missing from the response: the token needs Administration read")
    drift = differences(declared, live)
    if not drift:
        print(f"{name}: no drift")
        return NO_DRIFT
    print(f"{name}: drift")
    for field, live_value, wanted in drift:
        print(f"  - {field}: {json.dumps(live_value)} -> {json.dumps(wanted)}")
    if mode == "plan":
        return DRIFT
    payload = {section: declared} if section else declared
    response = api(["--method", "PATCH", endpoint, "--input", "-"], payload)
    applied = response.get(section) if section else response
    print(f"{name}: applied {json.dumps(applied)}")
    return NO_DRIFT


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "plan"
    repository = os.environ.get("GITHUB_REPOSITORY", "")
    if len(sys.argv) > 2 or mode not in MODES or not repository:
        print("usage: GITHUB_REPOSITORY=owner/repo residual.py [plan|apply]", file=sys.stderr)
        return FAILED
    try:
        return max(
            reconcile(endpoint, section, json.loads(declaration.read_text()), mode)
            for endpoint, section, declaration in residuals(repository)
        )
    except (OSError, json.JSONDecodeError, ApiFailure) as error:
        print(f"Residual reconciler failed: {error}", file=sys.stderr)
        return FAILED


if __name__ == "__main__":
    sys.exit(main())
