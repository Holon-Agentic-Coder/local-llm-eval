import importlib.util
from pathlib import Path

_ROOT_CONFTEST = Path(__file__).resolve().parents[2] / "tests" / "conftest.py"
_SPEC = importlib.util.spec_from_file_location("_root_tests_conftest", _ROOT_CONFTEST)
assert _SPEC and _SPEC.loader
_MODULE = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(_MODULE)
hermetic_test_guard = _MODULE.hermetic_test_guard
