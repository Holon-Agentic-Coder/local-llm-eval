# Decision 0003: engines are measured one at a time, and a turn is refused while another engine is on the host

Decided by: Thomas Han, maintainer, in #73. Status: accepted, 2026-12-11.

## Context

The benchmark hosts also serve inference for everyday work: this estate runs oMLX on its benchmark machines, and the
agent harness itself talks to them through oMLX. A cell measured while another engine holds model memory, memory
bandwidth or CPU measures the wrong thing, and the number still looks plausible. #6 already forbids pooling numbers
across host envelopes; two engines sharing one envelope is the same trap inside a single host.

## Decision

- **Strict sequencing.** Engines are measured one at a time, in a stated order, never concurrently. Concurrency is a
  variable the suites measure deliberately (#56, workload concurrency); it is never an accident of scheduling.
- **A quiescence gate before every turn.** Before an engine's turn, every other known engine on the host is probed. A
  turn is refused while any other engine is running or its process is present, and the refusal names the interferer.
  `--wait-seconds` polls instead, until the host is quiet or the wait runs out.
- **A standalone script, not an agent convenience.** The M1 Max and the M5 Max are each measured from their own checkout
  with no session around them, so `scripts/run_engines.py` carries the whole policy and runs anywhere the repository
  runs.
- **Detection is layered.** An HTTP status endpoint where one is known (Ollama today) reports `running`; process
  patterns cover the rest as `process`. Anything that is not `absent` blocks a turn.

## Alternatives rejected

**Measure concurrently and subtract interference afterwards.** Interference between resident models is not decomposable:
it is paging, bandwidth and cache pressure interacting through the OS.

**Trust the operator to stop other servers by hand.** The failure is silent — the number is wrong, not missing — and
this estate's own agents keep oMLX warm. A gate that refuses is the only check that survives an absent operator.

**Kill interfering engines automatically.** Destructive toward work the host exists to do, and it destroys the envelope
the refused run needed. Refusing and naming the interferer leaves the decision to the human.

## Consequences

A benchmark run on a host where oMLX holds a model refuses every engine's turn until oMLX unloads, which is the correct
answer but can stall a planned sweep; `--wait-seconds` is the escape. Process-pattern detection can both miss an engine
started under an unusual name and fire on an unrelated match, so #8's endpoint contracts refine it as they land. Engines
without an adapter are reported `no-adapter` rather than skipped silently, matching the rule that the scorecard shows
failures instead of omitting them.

## Triggers to revisit

Engines gain a standard way to report "serving a request right now", #8 settles per-engine endpoints, or a suite needs
several engines resident by design (for example a draft engine beside its target in one cell).
