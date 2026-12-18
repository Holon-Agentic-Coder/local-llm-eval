import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MAX_LINES = 350


def _tracked_budgeted_files() -> list[Path]:
    output = subprocess.check_output(
        ["git", "ls-files", "src/**/*.py", "scripts/**/*.py", "scripts/*.py"], cwd=ROOT, text=True
    )
    return sorted({ROOT / line for line in output.splitlines() if line.strip()})


def test_src_and_scripts_modules_stay_within_line_budget():
    oversized = []
    for path in _tracked_budgeted_files():
        line_count = len(path.read_text(encoding="utf-8").splitlines())
        if line_count > MAX_LINES:
            oversized.append(f"{path.relative_to(ROOT)}: {line_count} > {MAX_LINES}")
    assert oversized == []
