# Host envelope

Every measurement is conditional on the host envelope (`local_llm_eval.telemetry.host_envelope`). Two hosts with
different `envelope_id` values are never pooled by the [scorecard generator](scorecard.md).

## Fields captured

- `envelope_id`: `<machine_model>-<ram_gb>gb-wired<wired_limit_mb|default>`
- `machine_model`, `chip`, `ram_gb`, `os_version`: read from `sysctl` and `sw_vers`
- `wired_limit_mb`: `sysctl -n iogpu.wired_limit_mb` (critical for 64K–1M sweeps)
- `container_memory_cap_mb`: `null` on bare-metal macOS
- `thermal_state_at_start`: `nominal` / `fair` / `serious` / `critical` / `unknown`
- `swap_used_mb`, `load_avg_1m`: ambient state at capture time

## Usage

```console
uv run python scripts/capture_host_envelope.py --out artifacts/host_envelope.json
```
