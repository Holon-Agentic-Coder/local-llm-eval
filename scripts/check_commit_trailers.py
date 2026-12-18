import argparse
import re
import subprocess
import sys
from pathlib import Path

FORBIDDEN_PATTERNS = (
    ("co-authored-by", re.compile(r"^co-authored-by\s*:", re.IGNORECASE)),
    ("co-developed-by", re.compile(r"^co-developed-by\s*:", re.IGNORECASE)),
    ("generated-by", re.compile(r"^generated-by\s*:", re.IGNORECASE)),
    ("assisted-by", re.compile(r"^assisted-by\s*:", re.IGNORECASE)),
    ("generated-with-footer", re.compile(r"^\s*🤖\s*generated with\b", re.IGNORECASE)),
)


def find_forbidden_trailers(message: str) -> list[tuple[str, str]]:
    findings: list[tuple[str, str]] = []
    for raw_line in message.splitlines():
        line = raw_line.strip()
        for label, pattern in FORBIDDEN_PATTERNS:
            if pattern.search(line):
                findings.append((label, line))
    return findings


def check_commit_range(rev_range: str, repo_dir: Path | None = None) -> list[tuple[str, str, str]]:
    sep = "---COMMIT-TRAILER-END---"
    cmd = ["git", "log", f"--format=%H%n%B%n{sep}", rev_range]
    result = subprocess.run(cmd, cwd=repo_dir, capture_output=True, text=True, check=True)
    violations: list[tuple[str, str, str]] = []
    for chunk in result.stdout.split(sep):
        stripped = chunk.strip()
        if not stripped:
            continue
        sha, _, message = stripped.partition("\n")
        for label, line in find_forbidden_trailers(message):
            violations.append((sha.strip(), label, line))
    return violations


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="check_commit_trailers")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--message-file", type=Path, help="Check a commit message file.")
    group.add_argument("--range", dest="rev_range", default=None, help="Git revision range to check.")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv if argv is not None else sys.argv[1:])
    if args.message_file is not None:
        message = args.message_file.read_text(encoding="utf-8")
        findings = find_forbidden_trailers(message)
        for label, line in findings:
            print(f"forbidden attribution trailer ({label}): {line}", file=sys.stderr)
        return 1 if findings else 0

    rev_range = args.rev_range or "HEAD"
    violations = check_commit_range(rev_range)
    for sha, label, line in violations:
        print(f"{sha[:12]}: forbidden attribution trailer ({label}): {line}", file=sys.stderr)
    return 1 if violations else 0


if __name__ == "__main__":
    raise SystemExit(main())
