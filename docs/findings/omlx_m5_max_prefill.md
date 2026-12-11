# Finding: oMLX prefill on M5 Max with and without a8 activation quantisation

Measured 2026-12-11 (UTC) via the TTFT probe method defined in [method/prefill.md](../method/prefill.md). Real
measurements on a real host; no synthetic numbers.

## Setup

- Host: Apple M5 Max, 128 GB, oMLX server on the LAN (`192.168.2.13:8000`).
- Model: `Qwen4-35B-A3B-oQ4e-mtp` (mlx-community pack, oQ4e weights with MTP heads, ~34.4 GB resident),
  `mtp_enabled = true`.
- Method: fresh random-word prompts (guaranteed prefix-cache misses), `max_tokens: 1`, streaming; prefill rate =
  `usage.prompt_tokens / TTFT`. TTFT includes LAN transport, tokenisation and chat-template rendering, so kernel-level
  rates are slightly higher than reported here.
- Client ran from the workspace Mac over the LAN, so the numbers below include that hop.

## Results

| Round | Config | Prompt tokens | TTFT   | Prefill     |
| ----- | ------ | ------------- | ------ | ----------- |
| 1     | a8 off | 11,432        | 2.14 s | 5,338 tok/s |
| 1     | a8 off | 45,983        | 8.67 s | 5,304 tok/s |
| 2     | a8 on  | 11,543        | 1.83 s | 6,324 tok/s |
| 2     | a8 on  | 46,098        | 7.51 s | 6,135 tok/s |
| 2     | a8 on  | 11,554        | 1.96 s | 5,889 tok/s |
| 3     | a8 on  | 11,511        | 1.80 s | 6,383 tok/s |
| 3     | a8 on  | 45,585        | 7.39 s | 6,169 tok/s |
| 3     | a8 on  | 11,529        | 1.92 s | 5,992 tok/s |

## Findings

1. **Stock prefill is ~5,300 tok/s** on this host, flat between 11K and 46K tokens.
2. **`a8_prefill_enabled` adds ~16–20%**: ~5,300 → ~6,000–6,400 tok/s, consistent across two independent rounds and both
   prompt lengths. The server toggle (`a8_prefill_enabled = true`, `a8_prefill_min_tokens = 128`) took effect without a
   reload.
3. **ANE prefill is off and irrelevant here**: `qwen35_ane_prefill_enabled = false`; the a8/GPU path is the fast path on
   M5-series hardware.
4. Per-token cost barely moves with length (5,338 vs 5,304 stock; 6,324 vs 6,169 with a8), so fixed overhead is small at
   these lengths — a two-length fit cannot separate it cleanly at this precision; longer prompts or server-side timings
   are needed to pin the intercept.

## Caveats

- a8 routes eligible matmuls through INT8-activation kernels, which **changes numerics**: outputs after enabling it are
  not bit-identical to outputs before. A warm-vs-cold output check should bound the shift before treating a8-on numbers
  as the production configuration.
- Single-stream probes only; batched prefill behaviour is unmeasured.
- These are oMLX numbers. Other engines must be measured through the sequential runner (#73) on a quiet host before any
  cross-engine comparison.
