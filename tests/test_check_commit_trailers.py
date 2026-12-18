import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "check_commit_trailers.py"


def _run_cli(*args: str, cwd: Path | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        check=False,
    )


def test_clean_commit_message_passes(tmp_path):
    msg = tmp_path / "COMMIT_EDITMSG"
    msg.write_text("feat: add scorecard generator\n\nAll checks pass.\n", encoding="utf-8")
    result = _run_cli("--message-file", str(msg))
    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize(
    "trailer",
    [
        "Co-authored-by: Bot <bot@example.com>",
        "co-authored-by: Bot <bot@example.com>",
        "Co-developed-by: Bot <bot@example.com>",
        "Generated-by: Tool",
        "Assisted-by: Assistant",
        "🤖 Generated with [Claude Code](https://claude.com/claude-code)",
    ],
)
def test_forbidden_trailers_are_rejected(tmp_path, trailer):
    msg = tmp_path / "COMMIT_EDITMSG"
    msg.write_text(f"feat: something\n\n{trailer}\n", encoding="utf-8")
    result = _run_cli("--message-file", str(msg))
    assert result.returncode == 1
    assert "forbidden attribution trailer" in result.stderr


def test_commit_range_checks_git_history(tmp_path):
    env_git = ["git", "-C", str(tmp_path)]
    subprocess.run([*env_git, "init"], check=True, capture_output=True)
    subprocess.run([*env_git, "config", "user.name", "Test"], check=True, capture_output=True)
    subprocess.run([*env_git, "config", "user.email", "test@example.com"], check=True, capture_output=True)
    (tmp_path / "a.txt").write_text("one\n", encoding="utf-8")
    subprocess.run([*env_git, "add", "a.txt"], check=True, capture_output=True)
    subprocess.run([*env_git, "commit", "-m", "chore: initial"], check=True, capture_output=True)
    base = subprocess.check_output([*env_git, "rev-parse", "HEAD"], text=True).strip()

    (tmp_path / "b.txt").write_text("two\n", encoding="utf-8")
    subprocess.run([*env_git, "add", "b.txt"], check=True, capture_output=True)
    subprocess.run(
        [*env_git, "commit", "-m", "feat: second\n\nGenerated-by: AI"],
        check=True,
        capture_output=True,
    )

    bad = _run_cli("--range", f"{base}..HEAD", cwd=tmp_path)
    assert bad.returncode == 1
    assert "generated-by" in bad.stderr

    clean = _run_cli("--range", base, cwd=tmp_path)
    assert clean.returncode == 0, clean.stderr
