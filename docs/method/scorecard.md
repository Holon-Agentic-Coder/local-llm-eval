# Scorecard

A scorecard is generated strictly from validated [result records](result_record.md)
(`local_llm_eval.scorecard.render_scorecard` or `scripts/render_scorecard.py`). No single winner score is computed or
printed.

## Rules

- **Suite-separated.** `raw`, `cache` and `draft` suites each have their own section (`## Suite: <name>`), never
  combined into one table.
- **Envelopes are never pooled.** Within each suite, rows are grouped by `host.envelope_id`.
- **Caveats sit beside the numbers.** Each row prints the model's format, quantisation scheme and derived bits per
  weight, the cache layer's kind and capability (`probed`, `declared`, `absent`, `lossy`), single-sample (`n=1`) or
  `±stddev` spread, `ignore_eos` status, and any quality gate result.
- **Failures are never hidden.** `failed`, `refused` and `incompatible` records appear in the table with `—` for metric
  cells and `<status>: <reason>` in the caveats column, never as zeros or omitted rows.
- **Deterministic.** Records are sorted by their identity keys before rendering; regenerating from the same records in
  any order produces identical Markdown.
- **Traceable to the record.** Every row ends with an `[8-hex](#record-8-hex)` link to the `## Records` table at the
  bottom, which carries the full 64-character `record_id` SHA-256.
  `local_llm_eval.scorecard.verify_scorecard_traceability` fails if any rendered number does not match its linked record
  or if a record anchor is missing.

## Usage

```console
uv run python scripts/render_scorecard.py path/to/records.jsonl --out artifacts/scorecard.md
```

An example rendered from the pilot fixture records is in
[pilot_scorecard_example.md](../findings/pilot_scorecard_example.md).
