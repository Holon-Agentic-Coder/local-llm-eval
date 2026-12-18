import argparse
import sys
import time


def check_budget(start_epoch: float, now_epoch: float, budget_seconds: float, warn_only: bool) -> int:
    elapsed = max(0.0, now_epoch - start_epoch)
    if elapsed <= budget_seconds:
        print(f"CI runtime {elapsed:.1f}s is within {budget_seconds:.0f}s budget")
        return 0
    message = f"CI runtime {elapsed:.1f}s exceeded {budget_seconds:.0f}s budget"
    if warn_only:
        print(f"::warning::{message}")
        return 0
    print(f"::error::{message}", file=sys.stderr)
    return 1


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="check_ci_runtime_budget")
    parser.add_argument("--start-epoch", type=float, required=True)
    parser.add_argument("--budget-seconds", type=float, default=180.0)
    parser.add_argument("--warn-only", action="store_true")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv if argv is not None else sys.argv[1:])
    return check_budget(args.start_epoch, time.time(), args.budget_seconds, args.warn_only)


if __name__ == "__main__":
    raise SystemExit(main())
