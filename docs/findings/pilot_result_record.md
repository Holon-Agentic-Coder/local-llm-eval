# Pilot: result records from a real run

Run for #61, to prove that the [result record](../method/result_record.md) can be written from a real engine and passes
validation, and to find what the schema got wrong before any adapter depends on it.

## Model of record

`Qwen/Qwen4-35B-A3B` and its variants (maintainer, 2026-12-11). On Ollama the pack is `qwen4:35b-a3b`. Everything
earlier — a first pilot on pre-move models — is superseded and appears nowhere below; its only lasting legacies are the
schema-v2 fields it proved necessary and the method findings listed beneath, which the qwen4 re-run re-establishes on
the model of record.

## What will run

| Item    | Value                                                                                                                                                                    |
| :------ | :----------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Command | `uv run python scripts/run_engines.py --engines ollama --models qwen4:35b-a3b`                                                                                           |
| Host    | the benchmark host itself, driven by hand; agent traffic through oMLX interferes ([decision 0003](../decisions/benchmark_method/0003_engines_measured_one_at_a_time.md)) |
| Engine  | Ollama started with `ollama serve`, shipped defaults                                                                                                                     |
| Cell    | rounds; each round unloads the model (`keep_alive: 0`), then sends the same request cold and again warm                                                                  |
| Request | `/api/generate`, streaming, `think: false`, temperature 0, fixed seed, `num_predict` 256                                                                                 |
| Prompt  | a fixed instruction over this repository's `README.md`: real text, not generated                                                                                         |
| Files   | the model is fetched if absent and kept or removed per free disk ([decision 0002](../decisions/benchmark_method/0002_heavy_artefacts_fetched_per_run.md))                |

## Numbers

_Filled by the qwen4 re-run: per cache state, TTFT and load medians, prompt tokens evaluated against cached, prefill and
decode tokens/s, and the output hash agreement between cold and warm._

## Findings the re-run must establish on qwen4

Carried from the method work; each is a claim the qwen4 records must confirm or refute on the model of record:

1. **The engine's prompt count includes cached tokens.** A warm prefill rate computed over the engine's whole prompt
   count is wrong by the cached share; prefill is computed over evaluated tokens only, recorded separately (#53, #57).
2. **One record per request makes every distribution a single sample.** Where repetitions aggregate is for the
   statistical protocol (#56) and the scorecard (#62).
3. **"Cold" through an unload may not be disk-cold.** Weights can stay in the page cache across an engine unload, so a
   fast reload does not prove a cold read (#11).
4. **Warm output should equal cold output token for token** at temperature 0 — the first data point for cache
   correctness (#65), and a draft path that changes output fails like a lossy cache (#30).
5. **A model that fails to load becomes a `failed` record** with the engine's error as its reason; the scorecard shows
   it rather than omitting it (#3, #62).
6. **Some host facts have no unprivileged source yet.** Thermal state and the wired limit are recorded as `unknown` / OS
   default until #12 and #59 settle them.
7. **Bits per weight is derived, not nominal.** It is the pack's size in bits over its parameter count and includes any
   unquantised tensors and side payloads (#49).

## Reproducing

With Ollama running, from a clean checkout:

```console
uv run python scripts/run_engines.py --engines ollama --models qwen4:35b-a3b
```

or the pilot directly: `uv run python scripts/pilot_ollama.py qwen4:35b-a3b`. The runner fetches the model when it is
not present and then keeps it when the disk has room or removes it when it does not, refusing the download when free
space cannot cover it. The script exits non-zero if any record fails validation; the records, raw responses and the
model lifecycle log land under `artifacts/`.
