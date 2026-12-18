import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC_ROOT = ROOT / "src" / "local_llm_eval"
FORBIDDEN_DRIVER_IMPORTS = frozenset({"genai_bench", "aiperf", "vllm", "llama_benchy"})


def _resolve_import(node: ast.ImportFrom, module_parts: tuple[str, ...]) -> list[str]:
    if node.level == 0:
        return [node.module] if node.module else []
    base = module_parts[: len(module_parts) - node.level]
    if node.module:
        return [".".join((*base, node.module))]
    return [".".join((*base, alias.name)) for alias in node.names]


def imported_modules(source: str, module_parts: tuple[str, ...]) -> set[str]:
    tree = ast.parse(source)
    imports: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imports.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            imports.update(_resolve_import(node, module_parts))
    return imports


def find_forbidden_imports(source: str, rel_path: Path) -> list[str]:
    parts = ("local_llm_eval", *rel_path.with_suffix("").parts)
    if parts[-1] == "__init__":
        parts = parts[:-1]
    imports = imported_modules(source, parts)
    violations: list[str] = []
    for imp in sorted(imports):
        top = imp.split(".", 1)[0]
        if top in FORBIDDEN_DRIVER_IMPORTS:
            violations.append(f"{rel_path}: forbidden driver import {imp}")
        if (
            rel_path.parts
            and rel_path.parts[0] in {"engines", "caches"}
            and (imp.startswith("local_llm_eval.analysis") or imp == "local_llm_eval.scorecard")
        ):
            violations.append(f"{rel_path}: {rel_path.parts[0]} must not import {imp}")
    return violations


def test_src_tree_has_no_forbidden_imports():
    violations: list[str] = []
    for path in sorted(SRC_ROOT.rglob("*.py")):
        rel = path.relative_to(SRC_ROOT)
        violations.extend(find_forbidden_imports(path.read_text(encoding="utf-8"), rel))
    assert violations == []


def test_planted_forbidden_imports_are_caught():
    driver_hit = find_forbidden_imports("import genai_bench\n", Path("drivers/x.py"))
    assert driver_hit
    relative_hit = find_forbidden_imports("from .. import scorecard\n", Path("engines/x.py"))
    assert relative_hit
