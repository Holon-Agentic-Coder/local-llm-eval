# Decision 0002: heavy model files are fetched per run, then kept when the disk has room and removed when it does not

Decided by: Thomas Han, maintainer, in #61. Status: accepted, 2026-12-11.

## Context

Benchmarks measure weight packs of tens of gigabytes: quantised GGUFs, MTP-preserving MLX packs, draft heads and vision
projectors. #49 shows one checkpoint has 100+ published variants, so a host that keeps every pack it ever measures
accumulates hundreds of gigabytes of files that a run uses once. The pilot (#61) was the first code to put a model on
disk, and the question of whether packs are cached between runs had to be settled before adapters (#3, #13) built
download behaviour of their own.

The first ruling of 2026-12-11 was to delete every fetched pack after its run. The maintainer revised it the same day,
before this record landed: on a host with plenty of space, keeping the pack saves a re-download the next run pays
anyway; disk pressure is what should force removal. This record states the revised ruling.

## Decision

Model weights and other heavy artefacts (draft heads, `mmproj` files) are fetched by the run that measures them and
verified before anything runs. After the run, a fetched pack is **kept when the disk has plenty of space and removed
when keeping it would crowd the disk**.

- **One variant measured at a time.** Packs come and go per variant; measurement never holds two variants' worth of
  active use at once.
- **Pinned and verified.** Files are fetched by repo, revision and filename, and checked against the SHA-256 the
  publisher states for each file before anything runs. A mismatch is a `failed` record with its reason, not a
  measurement.
- **Keep when there is room.** After the run, the pack stays when free disk still covers the pack's own size plus the
  download margin — the disk can still comfortably hold another variant. A later run that finds the pack already present
  keeps it and never deletes it.
- **Remove under pressure.** When free disk cannot cover that bar, the run deletes what it fetched, always — including
  when a cell fails or the run is interrupted. The run removes only what it created; models the user already had are
  never touched, whatever the disk state.
- **Disk check before download.** A run refuses to start a download unless free space covers the files plus a margin.
- **The record says what was measured.** Each record pins the pack repo, revision and file SHA-256. The download, the
  keep and the cleanup are logged in the run directory.

## Alternatives rejected

**Always delete after the run** (the first ruling of 2026-12-11). Correct under disk pressure but pays a 30+ GB
re-download on every run of a host that had room to keep the pack; bandwidth is explicitly not a concern, so the
re-download buys nothing once the disk proves it can spare the files. Revised by the maintainer the same day.

**Always keep.** Saves every re-download but grows disk use with the variant ladder of #49 without bound, until the disk
itself becomes the failure.

**Keep everything and prune by age or size thresholds of our own.** More knobs to tune, and the threshold that matters
is not the pack's age but whether the disk can still hold the next variant — which is exactly what the
keep-when-there-is-room rule measures at the moment it matters.

**Trust the engine's own store as the retention boundary.** Ollama's blob store keeps downloaded layers after
`ollama rm` in some versions, and other engines have no store concept at all; the run owns the decision and verifies it
rather than delegating it.

## Consequences

The pilot pulls each model it does not find, refuses a download when free space under the output directory cannot cover
the registry manifest's layers plus a 10 GB margin, and after the turn either retains the pack (free disk still covers
the pack plus the margin) or deletes it, logging the decision to `model_lifecycle.jsonl` in the run directory. A model
that was already on the host is never removed by a run. On the Ollama registry path the pin is the manifest digest, a
SHA-256 the server verifies per blob during the pull; Hugging Face paths (#49, #29) check the SHA-256 the repository
states for each LFS file. Hosts with room accumulate packs between runs; hosts under pressure stay within one pack plus
margin.

## Triggers to revisit

The margin proves wrong in practice (too timid or too greedy), engines gain content-addressed lazy loading that makes
residency free, or #49's variant ladder makes accumulation measurably harmful on hosts the current bar calls "roomy".
