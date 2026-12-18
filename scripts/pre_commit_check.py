import re
import subprocess
import sys
from pathlib import Path

SCRATCH_EXTENSIONS = frozenset({".tmp", ".bak", ".orig"})
SCRATCH_PREFIXES = ("tmp/", "scratch/", "artifacts/")
CREDENTIAL_PATTERNS = (
    ("aws-access-key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("github-token", re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9_]{20,}|github_pat_[A-Za-z0-9_]{20,})\b")),
    ("openai-key", re.compile(r"\bsk-(?:proj-)?[A-Za-z0-9]{20,}\b")),
    ("anthropic-key", re.compile(r"\bsk-ant-[A-Za-z0-9_-]{20,}\b")),
    ("hf-token", re.compile(r"\bhf_[A-Za-z0-9]{20,}\b")),
    ("private-key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
)
EXEMPT_CREDENTIAL_SCAN = frozenset({"scripts/pre_commit_check.py", "tests/test_pre_commit_check.py"})


def is_scratch_path(rel_path: str) -> bool:
    posix = Path(rel_path).as_posix()
    if any(posix.startswith(prefix) or f"/{prefix}" in posix for prefix in SCRATCH_PREFIXES):
        return True
    return Path(posix).suffix.lower() in SCRATCH_EXTENSIONS


def find_credentials(text: str, rel_path: str) -> list[str]:
    if rel_path in EXEMPT_CREDENTIAL_SCAN:
        return []
    findings: list[str] = []
    for line_no, line in enumerate(text.splitlines(), start=1):
        for label, pattern in CREDENTIAL_PATTERNS:
            if pattern.search(line):
                findings.append(f"{rel_path}:{line_no}: potential credential ({label})")
    return findings


def staged_files(repo_dir: Path) -> list[str]:
    output = subprocess.check_output(
        ["git", "diff", "--cached", "--name-only", "--diff-filter=ACM"],
        cwd=repo_dir,
        text=True,
    )
    return [line for line in output.splitlines() if line.strip()]


def scan_staged(repo_dir: Path) -> list[str]:
    problems: list[str] = []
    for rel in sorted(staged_files(repo_dir)):
        if is_scratch_path(rel):
            problems.append(f"{rel}: scratch or artefact path must not be committed")
            continue
        content = subprocess.check_output(["git", "show", f":{rel}"], cwd=repo_dir, text=False)
        try:
            text = content.decode("utf-8")
        except UnicodeDecodeError:
            continue
        problems.extend(find_credentials(text, rel))
    return problems


def main(argv: list[str] | None = None) -> int:
    args = argv if argv is not None else sys.argv[1:]
    repo_dir = Path(args[0]) if args else Path.cwd()
    problems = scan_staged(repo_dir)
    for item in problems:
        print(item, file=sys.stderr)
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
