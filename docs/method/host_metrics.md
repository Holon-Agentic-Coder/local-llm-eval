# Host metrics collector (Apple Silicon)

`local_llm_eval.telemetry.host_metrics.collect_host_metrics` samples Apple Silicon host state without root by default;
root-only metrics are emitted as `null` with their reason.

| Metric                  | Unit    | Source                  | Privilege    | Caveat                                |
| :---------------------- | :------ | :---------------------- | :----------- | :------------------------------------ |
| `vm_free_mb`            | MB      | `vm_stat`               | unprivileged | Snapshot at sample time               |
| `vm_wired_mb`           | MB      | `vm_stat`               | unprivileged | Includes GPU wired allocations        |
| `vm_compressed_mb`      | MB      | `vm_stat`               | unprivileged | Indicates memory pressure before swap |
| `vm_pageouts`           | pages   | `vm_stat`               | unprivileged | Cumulative since boot; compare delta  |
| `swap_used_mb`          | MB      | `sysctl vm.swapusage`   | unprivileged | Compare delta across cell             |
| `memory_free_pct`       | percent | `memory_pressure`       | unprivileged | OS-reported free memory headroom      |
| `gpu_power_w`           | W       | `powermetrics` (future) | root         | `null` when `include_root=False`      |
| `memory_bandwidth_gb_s` | GB/s    | `powermetrics` (future) | root         | `null` when `include_root=False`      |
