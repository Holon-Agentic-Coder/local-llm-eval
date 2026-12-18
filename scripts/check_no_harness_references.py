import re
import subprocess
import sys
from pathlib import Path

HARNESS_PATTERNS = (
    ("todo-path", re.compile(r"(?<![A-Za-z0-9_])todo/")),
    ("subagent-dir", re.compile(r"\.subagent\b")),
    ("bean-id", re.compile(r"\bbean\s+\d{3,}\b", re.IGNORECASE)),
)
EXEMPT_PATHS = frozenset(
    {
        "scripts/check_no_harness_references.py",
        "tests/test_repository_hygiene.py",
    }
)


def find_harness_references(text: str, rel_path: str) -> list[str]:
    if rel_path in EXEMPT_PATHS:
        return []
    violations: list[str] = []
    for line_no, line in enumerate(text.splitlines(), start=1):
        for label, pattern in HARNESS_PATTERNS:
            if pattern.search(line):
                violations.append(f"{rel_path}:{line_no}: harness reference ({label})")
    return violations


def tracked_paths(root: Path) -> list[str]:
    output = subprocess.check_output(["git", "ls-files"], cwd=root, text=True)
    return [line for line in output.splitlines() if line.strip()]


def main(argv: list[str] | None = None) -> int:
    args = argv if argv is not None else sys.argv[1:]
    root = Path(args[0]) if args else Path.cwd()
    violations: list[str] = []
    for rel in sorted(tracked_paths(root)):
        path = root / rel
        if not path.is_file():
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        violations.extend(find_harness_references(text, rel))
    for item in violations:
        print(item, file=sys.stderr)
    return 1 if violations else 0


if __name__ == "__main__":
    raise SystemExit(main())
