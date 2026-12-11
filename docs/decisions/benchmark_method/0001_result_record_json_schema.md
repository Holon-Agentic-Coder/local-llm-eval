# Decision 0001: the result record is a closed, versioned JSON Schema with a content-hash identity

Decided by: Antigravity (agent), implementer, in #61. Status: accepted, 2026-12-11. A choice made while implementing,
not a maintainer ruling.

## Context

#61 asks for the schema of one measurement, so that every scorecard number resolves to exactly one record. #7 proposes
JSON Schema for the result record and TOML for specs, and a `src/local_llm_eval/` package. Nothing writes records yet:
no engine adapter or driver exists, so the schema has to be right before data arrives rather than fitted to it.

## Decision

- **JSON Schema, draft 2020-12, shipped inside the package** at `src/local_llm_eval/schemas/result_record_v1.json`,
  validated with `jsonschema`. The schema is the interface; Python reads it rather than defining it.
- **Closed objects and no optional fields.** `additionalProperties: false` everywhere and every field required; a value
  that does not apply is `null`.
- **`record_id` is the SHA-256 of the canonical record content.** It identifies a record and detects edits made after it
  was written.
- **Cross-field rules live in Python** beside the schema, in `local_llm_eval.result_record`, because they compare fields
  in ways a schema states poorly.
- **Versioned by whole files.** Any change to a field is a new schema file beside the old one; old records keep
  validating against their own version.
- **`src/` layout without a build backend**, as #7 proposes for the layout, started here with only the package and the
  record module. Tests reach it through pytest's `pythonpath`, since nothing is built or installed yet
  ([conventions decision 0004](../conventions/0004_add_only_what_is_needed_now.md)). #7 still owns the CLI, the spec
  models and the rest of the layout.

The working rules are in [docs/method/result_record.md](../../method/result_record.md); this record keeps the reasons.

## Alternatives rejected

**Pydantic models as the source of truth, exporting JSON Schema.** It gives typed Python objects, but makes the
interface a Python class: a schema change becomes a code change whose JSON output must be diffed to review, and tools in
other languages (#7 allows Swift helpers) would read a generated file. Typed models can be added later on top of the
schema.

**Open objects with optional fields.** Easier to write today, but a misspelt or forgotten field passes silently, and a
missing value cannot be told apart from a value that does not apply.

**A random UUID as `record_id`.** Unique, but it says nothing about content, so an edited record keeps its identity and
the scorecard would trace to numbers that were changed after the run.

**A semantic version inside one schema file.** Additive changes look cheap, but a closed schema makes every addition
breaking for old validators, and one file cannot validate both old and new records.

## Consequences

The project gains its first runtime dependency (`jsonschema==4.26.0`, pinned as
[conventions decision 0003](../conventions/0003_pin_every_direct_dependency.md) requires, with `referencing`, `rpds-py`
and `jsonschema-specifications`). Every field added later, by #12, #49, #57 or #59 for example, is a new schema version.
Hand-written records must be finished with `with_record_id` before they validate.

## Triggers to revisit

Records need fields that vary per engine in ways a closed schema cannot hold, validation becomes a measurable cost in a
run, or #7 settles on typed models that should own the interface.
