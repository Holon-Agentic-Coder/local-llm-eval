import importlib.util
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
FIXTURES = HERE / "fixtures"
SPEC = importlib.util.spec_from_file_location("residual", HERE.parent / "residual.py")
residual = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(residual)
DECLARED = json.loads(residual.DECLARATION.read_text())
REPOSITORY = "Holon-Agentic-Coder/local-llm-eval"
ENDPOINT = f"repos/{REPOSITORY}/code-scanning/default-setup"


class RecordedApi:
    def __init__(self, fixture):
        self.live = json.loads((FIXTURES / fixture).read_text())
        self.calls = []

    def __call__(self, arguments, payload=None):
        self.calls.append((arguments, payload))
        return self.live if arguments == [ENDPOINT] else {"run_id": 1, "run_url": "recorded"}


def writes(api):
    return [call for call in api.calls if "PATCH" in call[0]]


def test_declaration_matches_the_reference_repository():
    api = RecordedApi("default_setup_configured.json")
    assert residual.reconcile(REPOSITORY, DECLARED, "plan", api) == residual.NO_DRIFT
    assert writes(api) == []


def test_unconfigured_repository_is_drift_in_plan_mode_without_writing(capsys):
    api = RecordedApi("default_setup_not_configured.json")
    assert residual.reconcile(REPOSITORY, DECLARED, "plan", api) == residual.DRIFT
    assert writes(api) == []
    output = capsys.readouterr().out
    assert 'state: "not-configured" -> "configured"' in output
    assert 'languages: [] -> ["actions", "python"]' in output


def test_apply_mode_patches_the_declaration_once_on_drift():
    api = RecordedApi("default_setup_not_configured.json")
    assert residual.reconcile(REPOSITORY, DECLARED, "apply", api) == residual.NO_DRIFT
    assert writes(api) == [(["--method", "PATCH", ENDPOINT, "--input", "-"], DECLARED)]


def test_apply_mode_without_drift_writes_nothing():
    api = RecordedApi("default_setup_configured.json")
    assert residual.reconcile(REPOSITORY, DECLARED, "apply", api) == residual.NO_DRIFT
    assert writes(api) == []


def test_language_order_is_not_drift():
    live = {**DECLARED, "languages": list(reversed(DECLARED["languages"]))}
    assert residual.differences(DECLARED, live) == []


def test_api_failure_propagates():
    def failing(arguments, payload=None):
        raise residual.ApiFailure("HTTP 403")

    try:
        residual.reconcile(REPOSITORY, DECLARED, "plan", failing)
    except residual.ApiFailure:
        return
    raise AssertionError("an API failure must not read as no drift")
