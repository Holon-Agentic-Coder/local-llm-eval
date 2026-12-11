# The result record

One result record describes one measurement: one cell of the matrix, run once, on one host. Every number in the
scorecard resolves to exactly one record. The current schema is
[`src/local_llm_eval/schemas/result_record_v2.json`](../../src/local_llm_eval/schemas/result_record_v2.json) (JSON
Schema, draft 2020-12), beside version 1 in the same directory. `local_llm_eval.result_record.validate_record` checks a
record against the schema and against the cross-field rules below, and returns the list of problems (empty when the
record is valid). Why it is shaped this way is in
[benchmark_method decision 0001](../decisions/benchmark_method/0001_result_record_json_schema.md).

## Rules that hold for the whole record

- **Closed.** Every object refuses fields the schema does not declare, so a misspelt field fails instead of being
  silently dropped. A new field means a new schema version.
- **Every field present.** Nothing is optional. A value that does not apply or was not captured is `null` where the
  schema allows it, so a missing value is a statement, not an omission.
- **Identity is content.** `record_id` is the SHA-256 of the record's canonical JSON (keys sorted, no whitespace, UTF-8)
  with `record_id` itself left out. `with_record_id` fills it in; the validator recomputes it, so a record edited after
  it was written fails.
- **UTC timestamps.** `created_at` is `YYYY-MM-DDTHH:MM:SSZ`, read from the clock when the record is written.

## Sections

| Section          | Holds                                                                                                                                                                                                     | Owned by     |
| :--------------- | :-------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | :----------- |
| `schema_version` | `1`. Picks the schema file the record is validated against                                                                                                                                                | this page    |
| `host`           | The host envelope: `envelope_id`, machine model, chip, RAM, OS version, GPU wired limit, container memory cap, thermal state at the start of the cell. Records with different envelopes are never pooled  | #12          |
| `engine`         | Name, released version, source revision, the exact launch line as an argv list, and whether the configuration is the shipped `defaults` or `tuned`                                                        | #3           |
| `model`          | The variant identity: base repo and revision, pack repo and revision, format, quantisation scheme, effective bits per weight, resident and on-disk GB, and payload flags (MTP heads, vision, side tables) | #49          |
| `cache`          | The cache layer, its `kind` (`none`, `engine_native`, `placement`, `representation`), whether its capability was `probed`, `declared` or is `absent`, whether it is `lossy`, and its settings             | #4, #8, #9   |
| `draft`          | The draft source, the pinned draft artefact (repo and revision) and the draft depth                                                                                                                       | #28, #29     |
| `workload`       | Suite (`raw`, `cache`, `draft`), scenario, corpus slice, concurrency, target input and output tokens, and the sampler, including whether `ignore_eos` was honoured                                        | #53–#55, #63 |
| `driver`         | The bench driver, its version and the command it ran                                                                                                                                                      | #13          |
| `state`          | Cache state at the start (`cold`, `ram_warm`, `ssd_warm`), and the interleaving round and repetition number                                                                                               | #11, #56     |
| `outcome`        | `ok`, `refused`, `failed` or `incompatible`, and the reason for anything but `ok`                                                                                                                         | #62          |
| `tokens`         | Prompt tokens the engine counted, output tokens it produced, and the SHA-256 of the output, so work and answers can be compared across engines                                                            | #57, #65     |
| `metrics`        | Measured distributions keyed by snake_case metric name, each with unit, sample count, p50, p95, p99, mean and standard deviation                                                                          | #53, #54     |
| `hardware`       | Host readings keyed by snake_case name, each with unit, value (`null` when unavailable) and the source it was read from                                                                                   | #59          |
| `quality`        | `null`, or the quality gate: method, the baseline record it is compared with, the delta, the floor and whether it passed                                                                                  | #52, #65     |
| `artefacts`      | The files the record was derived from, each with kind, path and SHA-256                                                                                                                                   | #61          |

Heavy model files follow
[benchmark_method decision 0002](../decisions/benchmark_method/0002_heavy_artefacts_fetched_per_run.md): a run fetches
the pinned pack it measures, one variant at a time, and afterwards keeps it when the disk has room or removes it when
keeping it would crowd the disk, so a record's `model` section is the lasting statement of what was measured. The
download, the keep and the cleanup are logged beside the records in the run directory.

## Cross-field rules

The schema cannot express these, so the validator checks them after the schema passes:

| Rule                                                                                                                                        | Why                                                                      |
| :------------------------------------------------------------------------------------------------------------------------------------------ | :----------------------------------------------------------------------- |
| An `ok` record has no `reason` and at least one metric; any other outcome has a `reason`                                                    | Failed and refused cells are shown with their reason, never as zeros     |
| A cache of kind `none` is not `lossy`                                                                                                       | There is nothing to lose                                                 |
| A lossy cache with an `ok` outcome carries `quality`                                                                                        | Speed without a quality number is not a result for a lossy configuration |
| Draft source `none` has no artefact and no depth                                                                                            | A draft artefact without a draft source is a contradiction               |
| Draft sources that load a separate artefact (`draft_model`, `eagle3`, `dflash`, `dflash2`, `dspark`, `assistant`) pin its repo and revision | A trained draft is valid only beside the target it was trained for (#29) |
| `p50 <= p95 <= p99` for every metric                                                                                                        | Out-of-order percentiles mean the summary was computed wrongly           |
| `record_id` equals the SHA-256 of the content                                                                                               | A record edited after it was written no longer traces to its run         |

## Changing the schema

A change that adds, removes or renames a field, or tightens or loosens a value, is a new schema file
(`result_record_v<N>.json`) added beside the old one, with its number in `SCHEMA_FILES`. Records written under an older
version keep validating against that version. A version is retired only in a later change, once nothing still writes it.

| Version | Change                                                                                                                                                                                                                                                 | Why                                                                                                                  |
| :------ | :----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | :------------------------------------------------------------------------------------------------------------------- |
| 1       | First version                                                                                                                                                                                                                                          | #61                                                                                                                  |
| 2       | `null` allowed for `engine.revision`, `model.base_repo`, `model.base_revision`, the three `model.payload` flags and `workload.input_tokens` (no token target when the prompt comes from a corpus). Everything else, including every rule, as version 1 | The [Ollama pilot](../findings/pilot_result_record.md) could not fill them honestly: the engine does not report them |

## Not settled here

- **Scorecard traceability.** A test that fails when a scorecard number has no record belongs with the scorecard
  generator (#62).
- **One record per request or per run.** The [pilot](../findings/pilot_result_record.md) writes one record per request,
  which makes every distribution a single sample. Where repetitions are aggregated is for the statistical protocol (#56)
  and the scorecard (#62).
- **Field values.** Each section's owner issue may tighten its values, for example an enum of formats or the metric
  names, through a new schema version.
