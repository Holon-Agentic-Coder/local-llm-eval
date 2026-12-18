import subprocess
import sys

from local_llm_eval import cli
from local_llm_eval.drivers.subprocess_driver import DriverSpec


def test_cli_help_exits_zero():
    result = subprocess.run([sys.executable, "-m", "local_llm_eval.cli", "--help"], capture_output=True, text=True)
    assert result.returncode == 0
    assert "local-llm-eval" in result.stdout


def test_cli_engines_lists_registered_engines(capsys):
    assert cli.main(["engines"]) == 0
    output = capsys.readouterr().out
    assert "ollama:" in output


def test_driver_spec_builds_pinned_subprocess_command():
    spec = DriverSpec("genai-bench", "3.12", "genai-bench==0.0.5", "genai-bench")
    assert spec.command(["benchmark", "--help"]) == [
        "uv",
        "run",
        "--python",
        "3.12",
        "--with",
        "genai-bench==0.0.5",
        "genai-bench",
        "benchmark",
        "--help",
    ]
