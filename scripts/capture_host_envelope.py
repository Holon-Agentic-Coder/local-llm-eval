import argparse
import json
import sys
from pathlib import Path

from local_llm_eval.telemetry.host_envelope import capture_host_envelope


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="capture_host_envelope")
    parser.add_argument("--out", type=Path, default=None, help="Output JSON path (defaults to stdout).")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv if argv is not None else sys.argv[1:])
    envelope = capture_host_envelope()
    payload = json.dumps(envelope, indent=2) + "\n"
    if args.out is not None:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(payload, encoding="utf-8")
    else:
        sys.stdout.write(payload)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
