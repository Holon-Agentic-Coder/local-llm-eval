import argparse
import sys
from pathlib import Path

from local_llm_eval.engines.registry import ENGINES
from local_llm_eval.result_record import validate_record
from local_llm_eval.scorecard import load_records, render_scorecard


def _cmd_validate(paths: list[Path]) -> int:
    records = load_records(paths)
    failed = 0
    for index, record in enumerate(records):
        problems = validate_record(record)
        if problems:
            failed += 1
            print(f"record {index}: {'; '.join(problems)}", file=sys.stderr)
    print(f"validated {len(records)} record(s), {failed} invalid")
    return 1 if failed else 0


def _cmd_scorecard(paths: list[Path], out: Path | None, title: str) -> int:
    records = load_records(paths)
    markdown = render_scorecard(records, title=title)
    if out is not None:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(markdown, encoding="utf-8")
    else:
        sys.stdout.write(markdown)
    return 0


def _cmd_engines() -> int:
    for engine in ENGINES:
        print(f"{engine.name}: {engine.hint}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="local-llm-eval",
        description="Evaluate local LLM serving performance across inference engines and KV-cache layers.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    val = sub.add_parser("validate", help="Validate result record JSON/JSONL files.")
    val.add_argument("inputs", nargs="+", type=Path)

    sc = sub.add_parser("scorecard", help="Render a Markdown scorecard from result records.")
    sc.add_argument("inputs", nargs="+", type=Path)
    sc.add_argument("--out", type=Path, default=None)
    sc.add_argument("--title", default="Benchmark scorecard")

    sub.add_parser("engines", help="List registered inference engines.")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv if argv is not None else sys.argv[1:])
    if args.command == "validate":
        return _cmd_validate(args.inputs)
    if args.command == "scorecard":
        return _cmd_scorecard(args.inputs, args.out, args.title)
    return _cmd_engines()


if __name__ == "__main__":
    raise SystemExit(main())
