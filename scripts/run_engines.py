import argparse
import sys
import urllib.error

from local_llm_eval.engines.registry import ENGINES, Engine
from local_llm_eval.engines.sequencer import ABSENT, Outcome, engine_state, run_sequentially
from local_llm_eval.pilot import run as pilot_run
from local_llm_eval.pilot.ollama_client import OllamaError


def parse_args(argv):
    parser = argparse.ArgumentParser(
        prog="run_engines",
        description=(
            "Measures inference engines one at a time on this host, refusing a turn while any other engine is present."
        ),
    )
    parser.add_argument("--engines", default=",".join(engine.name for engine in ENGINES))
    parser.add_argument("--models", nargs="+", default=["qwen4:35b-a3b"])
    parser.add_argument("--wait-seconds", type=float, default=0.0)
    parser.add_argument("--poll-seconds", type=float, default=5.0)
    parser.add_argument("--rounds", type=int, default=2)
    parser.add_argument("--output-tokens", type=int, default=256)
    parser.add_argument("--out", default="artifacts/engines")
    parser.add_argument("--base-url", default="http://localhost:11434")
    return parser.parse_args(argv)


def ollama_outcome(engine: Engine, args) -> Outcome:
    argv = [
        *args.models,
        "--rounds",
        str(args.rounds),
        "--output-tokens",
        str(args.output_tokens),
        "--out",
        args.out,
        "--base-url",
        args.base_url,
    ]
    try:
        code = pilot_run.main(argv)
    except (OllamaError, urllib.error.URLError) as error:
        return Outcome(engine.name, "refused", f"engine not usable: {error}")
    return Outcome(engine.name, "ran" if code == 0 else "failed", f"pilot exit {code}", code)


def make_runner(args):
    def run_engine(engine: Engine) -> Outcome:
        if engine.name != "ollama":
            return Outcome(engine.name, "no-adapter", "no adapter yet; measurement lands with the engine adapters (#3)")
        if engine_state(engine) == ABSENT:
            return Outcome(engine.name, "refused", f"server not running; start it with `{engine.hint}`")
        return ollama_outcome(engine, args)

    return run_engine


def main(argv=None) -> int:
    args = parse_args(argv if argv is not None else sys.argv[1:])
    outcomes = run_sequentially(
        args.engines.split(","),
        make_runner(args),
        wait_s=args.wait_seconds,
        poll_s=args.poll_seconds,
    )
    for outcome in outcomes:
        print(f"{outcome.engine}: {outcome.status}" + (f" — {outcome.detail}" if outcome.detail else ""))
    return 1 if any(outcome.status in {"refused", "failed"} for outcome in outcomes) else 0


if __name__ == "__main__":
    raise SystemExit(main())
