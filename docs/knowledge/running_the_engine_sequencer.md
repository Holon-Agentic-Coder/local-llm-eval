# Running the engine sequencer

`scripts/run_engines.py` measures the inference engines of a host **one at a time**, and refuses a turn while any other
engine is present, because a cell measured beside a resident engine measures the wrong thing. Why the policy exists is
in [benchmark_method decision 0003](../decisions/benchmark_method/0003_engines_measured_one_at_a_time.md); this page is
how to run it. It is a standalone script: run it from a checkout on the host you want to measure, with no agent or
session around it.

## Prerequisites

- Python 3.13 and [uv](https://docs.astral.sh/uv/) (`conda install uv`), then `uv sync --locked` once in the checkout.
- The engine you want to measure, running or startable: today only Ollama has a measurement path, started with
  `ollama serve`. Other engines print `no-adapter` until their adapters land (#3).
- Free disk for the model: the runner fetches each model it does not already have and verifies it before running
  ([decision 0002](../decisions/benchmark_method/0002_heavy_artefacts_fetched_per_run.md)), refusing the download unless
  free space covers the pack plus a 10 GB margin. After the run the pack is kept when the disk still has room to spare
  it, and removed when keeping it would crowd the disk.

## Run it

```console
uv run python scripts/run_engines.py
```

That measures the first model (`qwen4:35b-a3b`) across every registered engine, in registry order. Each engine's turn
either runs, is refused with its reason, or reports `no-adapter`. The exit code is non-zero if any turn was refused or
failed.

Useful flags:

| Flag                | Meaning                                                                   | Default                  |
| :------------------ | :------------------------------------------------------------------------ | :----------------------- |
| `--engines a,b`     | Comma-separated engines to measure, in order; unknown names are refused   | every registered engine  |
| `--models M ...`    | Models to measure within each engine's turn                               | `qwen4:35b-a3b`          |
| `--wait-seconds N`  | Poll up to N seconds for the host to go quiet instead of refusing at once | `0` (refuse at once)     |
| `--poll-seconds N`  | Interval between quiescence polls while waiting                           | `5`                      |
| `--rounds N`        | Measurement rounds per model (each round: cold then warm)                 | `2`                      |
| `--output-tokens N` | Generated tokens per request                                              | `256`                    |
| `--out DIR`         | Run directory root for records and lifecycle logs                         | `artifacts/engines`      |
| `--base-url URL`    | Ollama endpoint                                                           | `http://localhost:11434` |

## What a run looks like

```console
$ uv run python scripts/run_engines.py --engines ollama,omlx --models qwen4:35b-a3b
ollama: ran — pilot exit 0
omlx: no-adapter — no adapter yet; measurement lands with the engine adapters (#3)
```

With oMLX holding a model on the same host, the Ollama turn is refused instead:

```console
ollama: refused — interference: omlx (process)
```

Unload the interfering engine (or pass `--wait-seconds 300` to wait for it) and run again. A refusal is the gate
working, not a bug.

## What lands on disk

Under `--out` (default `artifacts/engines/<UTC timestamp>/`, git-ignored):

- `records.jsonl` — one [result record](../method/result_record.md) per request, validated before the run exits;
- `model_lifecycle.jsonl` — every fetch, keep and removal of model files, with UTC timestamps;
- per model and round: the raw engine response and output, hashed into the record's `artefacts`.

A model the runner fetched is kept when free disk still covers the pack plus the margin, and removed when it does not;
models that were already on the host are never touched, whatever the disk state.

## Checking the engine registry

The engines, their detection (HTTP status endpoint where one is known, process patterns otherwise) and their start hints
live in `src/local_llm_eval/engines/registry.py`. When #8 settles per-engine endpoints, detection sharpens there; the
sequencing and the quiescence gate do not change.
