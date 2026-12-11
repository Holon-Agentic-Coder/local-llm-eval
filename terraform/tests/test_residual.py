import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
FIXTURES = HERE / "fixtures"
SCRIPT = HERE.parent / "residual.py"
SPEC = importlib.util.spec_from_file_location("residual", SCRIPT)
assert SPEC and SPEC.loader
residual = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(residual)
REPOSITORY = "Holon-Agentic-Coder/local-llm-eval"
(CODE_SCANNING_ENDPOINT, _, _), (REPOSITORY_ENDPOINT, SECTION, _) = residual.residuals(REPOSITORY)
DECLARED = json.loads(residual.CODE_SCANNING.read_text())
DECLARED_SECURITY = json.loads(residual.SECURITY_AND_ANALYSIS.read_text())
DECLARED_NON_PROVIDER_PATTERNS = DECLARED_SECURITY["secret_scanning_non_provider_patterns"]
UNDECLARED_NON_PROVIDER_PATTERNS = {
    "status": "disabled" if DECLARED_NON_PROVIDER_PATTERNS["status"] == "enabled" else "enabled"
}


class RecordedApi:
    def __init__(self, endpoint, live):
        self.endpoint = endpoint
        self.live = live
        self.calls = []

    def __call__(self, arguments, payload=None):
        self.calls.append((arguments, payload))
        return self.live if arguments == [self.endpoint] else {"run_id": 1, "run_url": "recorded"}


def recorded(fixture):
    return json.loads((FIXTURES / fixture).read_text())


def writes(api):
    return [call for call in api.calls if "PATCH" in call[0]]


def reconcile_code_scanning(fixture, mode):
    api = RecordedApi(CODE_SCANNING_ENDPOINT, recorded(fixture))
    return residual.reconcile(CODE_SCANNING_ENDPOINT, None, DECLARED, mode, api), api


def reconcile_security(live, mode):
    api = RecordedApi(REPOSITORY_ENDPOINT, live)
    return residual.reconcile(REPOSITORY_ENDPOINT, SECTION, DECLARED_SECURITY, mode, api), api


def live_unlike_the_declaration():
    live = recorded("repository_security_disabled.json")
    live["security_and_analysis"]["secret_scanning_non_provider_patterns"] = UNDECLARED_NON_PROVIDER_PATTERNS
    return live


def record_gh_api(monkeypatch, responses):
    reads = []

    def recorded_run(command, **_):
        endpoint = command[2]
        reads.append(endpoint)
        if endpoint not in responses:
            return subprocess.CompletedProcess(command, 1, stdout="", stderr="HTTP 403")
        return subprocess.CompletedProcess(command, 0, stdout=json.dumps(responses[endpoint]), stderr="")

    monkeypatch.setattr(residual.subprocess, "run", recorded_run)
    monkeypatch.setattr(residual.sys, "argv", ["residual.py", "plan"])
    monkeypatch.setenv("GITHUB_REPOSITORY", REPOSITORY)
    return reads


def run_script(*arguments, repository=REPOSITORY):
    environment = {key: value for key, value in os.environ.items() if key != "GITHUB_REPOSITORY"}
    if repository:
        environment["GITHUB_REPOSITORY"] = repository
    return subprocess.run(
        [sys.executable, "-I", str(SCRIPT), *arguments],
        check=False,
        capture_output=True,
        text=True,
        env=environment,
    )


def test_declaration_matches_the_reference_repository():
    result, api = reconcile_code_scanning("default_setup_configured.json", "plan")
    assert result == residual.NO_DRIFT
    assert writes(api) == []


def test_unconfigured_repository_is_drift_in_plan_mode_without_writing(capsys):
    result, api = reconcile_code_scanning("default_setup_not_configured.json", "plan")
    assert result == residual.DRIFT
    assert writes(api) == []
    output = capsys.readouterr().out
    assert 'state: "not-configured" -> "configured"' in output
    assert 'languages: [] -> ["actions", "python"]' in output


def test_apply_mode_patches_the_declaration_once_on_drift():
    result, api = reconcile_code_scanning("default_setup_not_configured.json", "apply")
    assert result == residual.NO_DRIFT
    assert writes(api) == [(["--method", "PATCH", CODE_SCANNING_ENDPOINT, "--input", "-"], DECLARED)]


def test_apply_mode_without_drift_writes_nothing():
    result, api = reconcile_code_scanning("default_setup_configured.json", "apply")
    assert result == residual.NO_DRIFT
    assert writes(api) == []


def test_language_order_is_not_drift():
    live = {**DECLARED, "languages": list(reversed(DECLARED["languages"]))}
    assert residual.differences(DECLARED, live) == []


def test_security_declaration_matches_what_github_keeps():
    result, api = reconcile_security(recorded("repository_security_disabled.json"), "plan")
    assert result == residual.NO_DRIFT
    assert writes(api) == []


def test_non_provider_patterns_unlike_the_declaration_are_drift_in_plan_mode_without_writing(capsys):
    result, api = reconcile_security(live_unlike_the_declaration(), "plan")
    assert result == residual.DRIFT
    assert writes(api) == []
    output = capsys.readouterr().out
    live_value, wanted = json.dumps(UNDECLARED_NON_PROVIDER_PATTERNS), json.dumps(DECLARED_NON_PROVIDER_PATTERNS)
    assert f"secret_scanning_non_provider_patterns: {live_value} -> {wanted}" in output


def test_apply_mode_patches_only_the_declared_security_fields():
    result, api = reconcile_security(live_unlike_the_declaration(), "apply")
    assert result == residual.NO_DRIFT
    assert writes(api) == [
        (["--method", "PATCH", REPOSITORY_ENDPOINT, "--input", "-"], {"security_and_analysis": DECLARED_SECURITY})
    ]


def test_non_provider_patterns_matching_the_declaration_are_not_drift():
    live = recorded("repository_security_disabled.json")
    live["security_and_analysis"].update(DECLARED_SECURITY)
    result, api = reconcile_security(live, "apply")
    assert result == residual.NO_DRIFT
    assert writes(api) == []


def test_security_section_hidden_from_the_token_fails_instead_of_reading_as_drift():
    try:
        reconcile_security({"full_name": REPOSITORY}, "plan")
    except residual.ApiFailure as error:
        assert "Administration read" in str(error)
        return
    raise AssertionError("a response without security_and_analysis must fail the run")


def test_api_failure_propagates():
    def failing(arguments, payload=None):
        raise residual.ApiFailure("HTTP 403")

    try:
        residual.reconcile(CODE_SCANNING_ENDPOINT, None, DECLARED, "plan", failing)
    except residual.ApiFailure:
        return
    raise AssertionError("an API failure must not read as no drift")


def test_missing_repository_fails_before_any_read():
    result = run_script("plan", repository="")
    assert result.returncode == residual.FAILED
    assert "usage:" in result.stderr


def test_unknown_mode_fails_before_any_read():
    result = run_script("destroy")
    assert result.returncode == residual.FAILED
    assert "usage:" in result.stderr


def test_extra_argument_fails_before_any_read():
    result = run_script("plan", "apply")
    assert result.returncode == residual.FAILED
    assert "usage:" in result.stderr


def test_main_exits_with_the_worse_of_the_two_residual_results(monkeypatch):
    reads = record_gh_api(
        monkeypatch,
        {
            CODE_SCANNING_ENDPOINT: recorded("default_setup_configured.json"),
            REPOSITORY_ENDPOINT: live_unlike_the_declaration(),
        },
    )
    assert residual.main() == residual.DRIFT
    assert reads == [CODE_SCANNING_ENDPOINT, REPOSITORY_ENDPOINT]


def test_main_with_drift_in_both_residuals_exits_drift(monkeypatch):
    reads = record_gh_api(
        monkeypatch,
        {
            CODE_SCANNING_ENDPOINT: recorded("default_setup_not_configured.json"),
            REPOSITORY_ENDPOINT: live_unlike_the_declaration(),
        },
    )
    assert residual.main() == residual.DRIFT
    assert reads == [CODE_SCANNING_ENDPOINT, REPOSITORY_ENDPOINT]


def test_main_without_drift_in_either_residual_exits_no_drift(monkeypatch):
    live = recorded("repository_security_disabled.json")
    live["security_and_analysis"].update(DECLARED_SECURITY)
    record_gh_api(
        monkeypatch,
        {CODE_SCANNING_ENDPOINT: recorded("default_setup_configured.json"), REPOSITORY_ENDPOINT: live},
    )
    assert residual.main() == residual.NO_DRIFT


def test_main_fails_on_the_first_failed_read_without_reading_further(monkeypatch, capsys):
    reads = record_gh_api(monkeypatch, {REPOSITORY_ENDPOINT: recorded("repository_security_disabled.json")})
    assert residual.main() == residual.FAILED
    assert reads == [CODE_SCANNING_ENDPOINT]
    assert "HTTP 403" in capsys.readouterr().err
