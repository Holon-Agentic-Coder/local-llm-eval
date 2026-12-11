import argparse
import json
import os
import random
import string
import sys
import time
import urllib.request
from collections.abc import Sequence

TOKENS_PER_RANDOM_WORD = 1.3
# why: random 3-10 letter lowercase words average about 1.3 tokens under the
# byte-pair vocabularies of current chat models; the server's usage field
# supplies the exact count afterwards regardless of this estimate.


def build_prompt(target_tokens: int, seed: int) -> str:
    rng = random.Random(seed)
    words = []
    estimated = 0.0
    while estimated < target_tokens:
        words.append("".join(rng.choices(string.ascii_lowercase, k=rng.randint(3, 10))))
        estimated += TOKENS_PER_RANDOM_WORD
    return " ".join(words)


def measure_ttft(base_url: str, model: str, api_key: str | None, prompt: str, timeout: float) -> tuple[float, int]:
    body = {
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "max_tokens": 1,
        "stream": True,
        "stream_options": {"include_usage": True},
    }
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    request = urllib.request.Request(
        f"{base_url.rstrip('/')}/v1/chat/completions",
        data=json.dumps(body).encode(),
        headers=headers,
    )
    started = time.monotonic()
    first_token_at = None
    prompt_tokens = -1
    with urllib.request.urlopen(request, timeout=timeout) as response:
        for raw in response:
            line = raw.decode().strip()
            if not line.startswith("data:"):
                continue
            payload = line[len("data:") :].strip()
            if payload == "[DONE]":
                break
            chunk = json.loads(payload)
            if chunk.get("usage"):
                prompt_tokens = chunk["usage"]["prompt_tokens"]
            for choice in chunk.get("choices", []):
                delta = choice.get("delta") or {}
                if delta.get("content") and first_token_at is None:
                    first_token_at = time.monotonic()
    if first_token_at is None:
        raise RuntimeError("stream produced no content before finishing")
    return first_token_at - started, prompt_tokens


def fit_fixed_and_per_token(samples: Sequence[tuple[float, float]]) -> tuple[float, float]:
    n = len(samples)
    sum_x = sum(tokens for tokens, _ in samples)
    sum_y = sum(ttft for _, ttft in samples)
    sum_xx = sum(tokens * tokens for tokens, _ in samples)
    sum_xy = sum(tokens * ttft for tokens, ttft in samples)
    denominator = n * sum_xx - sum_x * sum_x
    per_token = (n * sum_xy - sum_x * sum_y) / denominator
    fixed = (sum_y - per_token * sum_x) / n
    return fixed, per_token


def parse_lengths(value: str) -> list[int]:
    lengths = [int(part) for part in value.split(",") if part.strip()]
    if not lengths:
        raise argparse.ArgumentTypeError("expected at least one comma-separated length")
    return lengths


def run_probe(args: argparse.Namespace) -> list[dict]:
    api_key = os.environ.get(args.api_key_env) if args.api_key_env else None
    results = []
    for length in args.lengths:
        for repeat in range(args.repeats):
            seed = args.seed + length * 1000 + repeat
            prompt = build_prompt(length, seed)
            ttft, prompt_tokens = measure_ttft(args.base_url, args.model, api_key, prompt, args.timeout)
            results.append(
                {
                    "requested_tokens": length,
                    "prompt_tokens": prompt_tokens,
                    "ttft_seconds": round(ttft, 3),
                    "prefill_tokens_per_second": round(prompt_tokens / ttft),
                    "repeat": repeat,
                }
            )
            print(
                f"prompt_tokens={prompt_tokens} ttft={ttft:.2f}s "
                f"prefill={prompt_tokens / ttft:.0f} tok/s (target={length} repeat={repeat})",
                file=sys.stderr,
            )
    return results


def print_fit(results: Sequence[dict]) -> None:
    by_length: dict[int, list[tuple[int, float]]] = {}
    for result in results:
        by_length.setdefault(result["requested_tokens"], []).append((result["prompt_tokens"], result["ttft_seconds"]))
    if len(by_length) < 2:
        return
    means = [(sum(t for t, _ in s) / len(s), sum(y for _, y in s) / len(s)) for s in by_length.values()]
    fixed, per_token = fit_fixed_and_per_token(means)
    print(
        f"fit over {len(means)} prompt lengths: fixed={fixed * 1000:.0f} ms, "
        f"per_token={per_token * 1000:.3f} ms/token ({1 / per_token:.0f} tok/s ceiling)",
        file=sys.stderr,
    )


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Measure server prefill rate with max_tokens=1 cache-miss probes.")
    parser.add_argument("--base-url", default="http://localhost:8000")
    parser.add_argument("--model", required=True)
    parser.add_argument("--api-key-env", default="OMLX_API_KEY")
    parser.add_argument("--lengths", type=parse_lengths, default=[4096, 16384], metavar="TOKENS,...")
    parser.add_argument("--repeats", type=int, default=1)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--timeout", type=float, default=600.0)
    parser.add_argument("--json", metavar="PATH", help="write the probe results as JSON to PATH")
    args = parser.parse_args(argv)
    results = run_probe(args)
    print_fit(results)
    if args.json:
        with open(args.json, "w") as handle:
            json.dump(results, handle, indent=1)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
