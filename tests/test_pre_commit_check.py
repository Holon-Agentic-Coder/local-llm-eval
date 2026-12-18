import subprocess
import sys
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "pre_commit_check.py"


def _git(repo: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True)


def _init_repo(tmp_path: Path) -> Path:
    _git(tmp_path, "init")
    _git(tmp_path, "config", "user.name", "Test")
    _git(tmp_path, "config", "user.email", "test@example.com")
    return tmp_path


def test_pre_commit_rejects_staged_fake_key_and_scratch_file(tmp_path):
    repo = _init_repo(tmp_path)
    secret_file = repo / "config.py"
    secret_file.write_text('TOKEN = "ghp_1234567890abcdefghij1234567890"\n', encoding="utf-8")
    _git(repo, "add", "config.py")

    scratch_file = repo / "notes.tmp"
    scratch_file.write_text("scratch\n", encoding="utf-8")
    _git(repo, "add", "notes.tmp")

    result = subprocess.run([sys.executable, str(SCRIPT), str(repo)], capture_output=True, text=True, check=False)
    assert result.returncode == 1
    assert "github-token" in result.stderr
    assert "notes.tmp" in result.stderr


def test_pre_commit_allows_clean_staged_file(tmp_path):
    repo = _init_repo(tmp_path)
    clean = repo / "app.py"
    clean.write_text("x = 1\n", encoding="utf-8")
    _git(repo, "add", "app.py")

    result = subprocess.run([sys.executable, str(SCRIPT), str(repo)], capture_output=True, text=True, check=False)
    assert result.returncode == 0, result.stderr
