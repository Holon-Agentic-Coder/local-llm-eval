# Isolating prefill: what a `max_tokens: 1` request measures

Story 6 of epic #6. Method definition for comparing prefill across engines; measured numbers live in
[findings](../findings/omlx_m5_max_qwen4_prefill.md), not here.

## Definitions

- **TTFT (time to first token)**: client-observed wall time from sending the request to receiving the first
  content-bearing stream chunk. It is the only prefill timing a black-box client can observe without engine cooperation.
- **Prefill tokens/second**: `usage.prompt_tokens / TTFT`. The token count comes from the server, never from a
  client-side estimate, so the rate is exact for the prompt the server actually processed.

## What TTFT includes besides the forward pass

Every component below is included in a client-observed TTFT unless an engine reports it separately:

| Component                        | Notes                                                                                                                            |
| -------------------------------- | -------------------------------------------------------------------------------------------------------------------------------- |
| Network transport                | Request upload and first-chunk delivery; matters on LAN probes                                                                   |
| HTTP handling and auth           | Server-side request parsing                                                                                                      |
| Tokenisation                     | Prompt text to token ids                                                                                                         |
| Chat-template rendering          | Model-specific wrapper before tokenisation                                                                                       |
| Prefix-cache lookup and restore  | A cache hit changes what is measured; probes must force misses                                                                   |
| KV and capacity reservation      | Scheduler work proportional to context                                                                                           |
| First-request compilation        | Kernel/graph compilation on the first request after load; excluded by warming the model with one throwaway request before timing |
| The forward pass over the prompt | The only component the comparison actually wants                                                                                 |
| Sampling and emitting one token  | The `max_tokens: 1` token                                                                                                        |

## What it hides

- Decode throughput and steady-state memory behaviour (no tokens are generated).
- Batched-prefill behaviour (a probe runs one request; batching changes per-token cost).
- MoE expert routing under load (single-stream probes see one expert path at a time).
- Long-output stability: a fast TTFT says nothing about sustained generation.

## Method

The reproducible tool is [`scripts/probe_prefill.py`](../../scripts/probe_prefill.py):

1. Force a cache miss: build a fresh random-word prompt per probe (deterministic seeds, no repetition across runs
   against a warmed cache).
2. Send `max_tokens: 1` with streaming and `stream_options.include_usage`.
3. Time TTFT to the first content chunk; take `prompt_tokens` from `usage`.
4. Repeat across at least two prompt lengths (for example 4K and 16K, plus a long one) so a least-squares fit separates
   **fixed overhead** (intercept, ms) from **per-token cost** (slope, ms/token). A slow fixed cost must never be
   reported as slow per-token prefill.
5. Warm the model with one uncounted request before timing when the model was freshly loaded, so compilation cost stays
   out of the numbers.

## Per-engine accounting

| Engine    | Reported prefill timing                | What it excludes                                      | Status                  |
| --------- | -------------------------------------- | ----------------------------------------------------- | ----------------------- |
| oMLX      | none exposed; TTFT probe is the method | network, tokenisation, template                       | measured (see findings) |
| llama.cpp | `timings.prompt_ms`, `prompt_n`        | tokenisation is timed separately via `timings` fields | declared, unverified    |
| vMLX      | `/health` aggregates                   | per-request breakout                                  | declared, unverified    |
| LM Studio | `stats` field                          | varies by build                                       | declared, unverified    |

Declared rows become measured rows when the engine is run through the sequential runner (#73) on a quiet host; until
then they are named but not trusted.

## Exit status

The method and the oMLX measurement are done. Comparing prefill on two engines with every component named still requires
a second engine run on a quiet host, which is human-driven per the interference ruling (decision 0003).
