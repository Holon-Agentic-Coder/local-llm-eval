# local-llm-eval

Evaluates the performance of local LLMs as served by different inference engines. The model is held constant so that
the engine is the only variable.

## Test suites

**Raw performance.** Cold, cache-free measurements of the two phases of inference:

- **prefill** — prompt processing throughput and time to first token;
- **decode** — token generation throughput and inter-token latency.

**Prefill-cache performance.** The same workloads replayed against a warm prefill cache, measuring what the cache is
worth: time to first token on a hit against a miss, cache hit rate, and effective prefill throughput.

## Tracking

Work is tracked as GitHub issues in this repository.
