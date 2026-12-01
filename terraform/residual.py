import json
import os
import subprocess
import sys
from pathlib import Path

DECLARATION = Path(__file__).resolve().parent / "code_scanning.json"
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


def comparable(field, value):
    return sorted(value or []) if field == "languages" else value


def differences(declared, live):
    return [
        (field, live.get(field), wanted)
        for field, wanted in declared.items()
        if comparable(field, live.get(field)) != comparable(field, wanted)
    ]


def reconcile(repository, declared, mode, api=gh_api):
    endpoint = f"repos/{repository}/code-scanning/default-setup"
    drift = differences(declared, api([endpoint]))
    if not drift:
        print(f"{endpoint}: no drift")
        return NO_DRIFT
    print(f"{endpoint}: drift")
    for field, live, wanted in drift:
        print(f"  - {field}: {json.dumps(live)} -> {json.dumps(wanted)}")
    if mode == "plan":
        return DRIFT
    response = api(["--method", "PATCH", endpoint, "--input", "-"], declared)
    print(f"{endpoint}: applied {json.dumps(response)}")
    return NO_DRIFT


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "plan"
    repository = os.environ.get("GITHUB_REPOSITORY", "")
    if len(sys.argv) > 2 or mode not in MODES or not repository:
        print("usage: GITHUB_REPOSITORY=owner/repo residual.py [plan|apply]", file=sys.stderr)
        return FAILED
    try:
        declared = json.loads(DECLARATION.read_text())
        return reconcile(repository, declared, mode)
    except (OSError, json.JSONDecodeError, ApiFailure) as error:
        print(f"Residual reconciler failed: {error}", file=sys.stderr)
        return FAILED


if __name__ == "__main__":
    sys.exit(main())
