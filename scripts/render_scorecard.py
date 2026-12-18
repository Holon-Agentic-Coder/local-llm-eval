import argparse
import sys
from pathlib import Path

from local_llm_eval.scorecard import load_records, render_scorecard


def _collect_paths(inputs: list[Path]) -> list[Path]:
    paths: list[Path] = []
    for item in inputs:
        if item.is_dir():
            paths.extend(sorted(item.rglob("*.json")))
            paths.extend(sorted(item.rglob("*.jsonl")))
        else:
            paths.append(item)
    return sorted(set(paths))


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="render_scorecard",
        description="Render a Markdown scorecard from validated result record JSON/JSONL files.",
    )
    parser.add_argument("inputs", nargs="+", type=Path, help="Result record files or directories.")
    parser.add_argument("--out", type=Path, default=None, help="Output Markdown path (defaults to stdout).")
    parser.add_argument("--title", default="Benchmark scorecard", help="Scorecard heading.")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv if argv is not None else sys.argv[1:])
    paths = _collect_paths(args.inputs)
    records = load_records(paths)
    markdown = render_scorecard(records, title=args.title)
    if args.out is not None:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(markdown, encoding="utf-8")
    else:
        sys.stdout.write(markdown)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
