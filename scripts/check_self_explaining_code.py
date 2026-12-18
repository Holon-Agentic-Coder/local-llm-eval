import ast
import io
import re
import subprocess
import sys
import tokenize
from pathlib import Path

DIRECTIVE_RE = re.compile(
    r"^#\s*(?:why:|noqa\b|type:\s*|pragma:\s*|fmt:\s*|shellcheck\b|ruff:|pyright:)", re.IGNORECASE
)
TRACKED_SUFFIXES = frozenset({".py", ".yml", ".yaml", ".toml", ".tf"})


def is_allowed_comment(comment: str, line_no: int = 0) -> bool:
    stripped = comment.strip()
    if line_no == 1 and stripped.startswith("#!"):
        return True
    return bool(DIRECTIVE_RE.match(stripped))


def _docstring_violations(source: str, path: Path) -> list[str]:
    tree = ast.parse(source, filename=str(path))
    violations: list[str] = []
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Module | ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef)
            and node.body
            and isinstance(node.body[0], ast.Expr)
            and isinstance(node.body[0].value, ast.Constant)
            and isinstance(node.body[0].value.value, str)
        ):
            violations.append(f"{path}:{node.body[0].lineno}: docstring is not allowed; use self-explaining names")
    return violations


def _python_comment_violations(source: str, path: Path) -> list[str]:
    violations: list[str] = []
    tokens = tokenize.generate_tokens(io.StringIO(source).readline)
    why_block: tuple[int, int] | None = None
    for tok_type, tok_string, start, _, _ in tokens:
        if tok_type != tokenize.COMMENT:
            continue
        line_no, col = start
        if tok_string.lstrip("#").lstrip().lower().startswith("why:"):
            why_block = (line_no, col)
            continue
        if why_block is not None and line_no == why_block[0] + 1 and col == why_block[1]:
            why_block = (line_no, col)
            continue
        why_block = None
        if not is_allowed_comment(tok_string, line_no):
            violations.append(f"{path}:{line_no}: disallowed comment ({tok_string.strip()}); use # why: if needed")
    return violations


def _extract_hash_comment(line: str) -> str | None:
    in_single = False
    in_double = False
    escaped = False
    for index, ch in enumerate(line):
        if escaped:
            escaped = False
            continue
        if ch == "\\" and in_double:
            escaped = True
            continue
        if ch == "'" and not in_double:
            in_single = not in_single
        elif ch == '"' and not in_single:
            in_double = not in_double
        elif ch == "#" and not in_single and not in_double:
            return line[index:]
    return None


def _text_comment_violations(source: str, path: Path) -> list[str]:
    violations: list[str] = []
    why_block: tuple[int, int] | None = None
    for line_no, line in enumerate(source.splitlines(), start=1):
        comment = _extract_hash_comment(line)
        if comment is None:
            why_block = None
            continue
        col = len(line) - len(comment)
        if comment.lstrip("#").lstrip().lower().startswith("why:"):
            why_block = (line_no, col)
            continue
        if why_block is not None and line_no == why_block[0] + 1 and col == why_block[1]:
            why_block = (line_no, col)
            continue
        why_block = None
        if not is_allowed_comment(comment, line_no):
            violations.append(f"{path}:{line_no}: disallowed comment ({comment.strip()}); use # why: if needed")
    return violations


def check_file(path: Path) -> list[str]:
    source = path.read_text(encoding="utf-8")
    if path.suffix == ".py":
        return _docstring_violations(source, path) + _python_comment_violations(source, path)
    return _text_comment_violations(source, path)


def tracked_files(root: Path) -> list[Path]:
    output = subprocess.check_output(["git", "ls-files"], cwd=root, text=True)
    return [root / line for line in output.splitlines() if Path(line).suffix in TRACKED_SUFFIXES]


def main(argv: list[str] | None = None) -> int:
    args = argv if argv is not None else sys.argv[1:]
    paths = [Path(arg) for arg in args] if args else tracked_files(Path.cwd())
    violations: list[str] = []
    for path in sorted(paths):
        if path.is_file() and path.suffix in TRACKED_SUFFIXES:
            violations.extend(check_file(path))
    for item in violations:
        print(item, file=sys.stderr)
    return 1 if violations else 0


if __name__ == "__main__":
    raise SystemExit(main())
