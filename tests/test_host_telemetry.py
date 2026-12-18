from local_llm_eval.telemetry.host_envelope import capture_host_envelope, record_host_section
from local_llm_eval.telemetry.host_metrics import collect_host_metrics

VM_STAT_SAMPLE = """Mach Virtual Memory Statistics: (page size of 16384 bytes)
Pages free:                              120000.
Pages active:                            400000.
Pages wired down:                        250000.
Pages occupied by compressor:             30000.
Pageouts:                                    42.
"""

MEMORY_PRESSURE_SAMPLE = """The system has 137438953472 (8388608 pages with a page size of 16384).
System-wide memory free percentage: 64%
"""


def _fake_runner(responses: dict[tuple[str, ...], str]):
    def run(cmd: list[str]) -> str:
        key = tuple(cmd)
        if key not in responses:
            raise FileNotFoundError(cmd)
        return responses[key]

    return run


def test_capture_host_envelope_builds_deterministic_envelope():
    runner = _fake_runner(
        {
            ("sysctl", "-n", "hw.model"): "Mac17,6",
            ("sysctl", "-n", "machdep.cpu.brand_string"): "Apple M5 Max",
            ("sysctl", "-n", "hw.memsize"): str(128 * 1024**3),
            ("sw_vers", "-productVersion"): "27.2.1",
            ("sysctl", "-n", "iogpu.wired_limit_mb"): "110592",
            ("sysctl", "-n", "vm.swapusage"): "total = 1024.00M  used = 128.50M  free = 895.50M  (encrypted)",
            ("sysctl", "-n", "vm.loadavg"): "{ 1.42 1.38 1.25 }",
        }
    )
    envelope = capture_host_envelope(runner)
    assert envelope["envelope_id"] == "Mac17,6-128gb-wired110592"
    assert envelope["ram_gb"] == 128.0
    assert envelope["wired_limit_mb"] == 110592
    assert envelope["swap_used_mb"] == 128.5
    assert envelope["load_avg_1m"] == 1.42
    section = record_host_section(envelope)
    assert "swap_used_mb" not in section
    assert section["envelope_id"] == "Mac17,6-128gb-wired110592"


def test_collect_host_metrics_unprivileged_parses_apple_silicon_outputs():
    runner = _fake_runner(
        {
            ("vm_stat",): VM_STAT_SAMPLE,
            ("sysctl", "vm.swapusage"): "total = 0.00M  used = 0.00M  free = 0.00M  (encrypted)",
            ("memory_pressure",): MEMORY_PRESSURE_SAMPLE,
        }
    )
    readings = collect_host_metrics(runner, include_root=False)
    assert readings["vm_free_mb"]["value"] == round(120000 * 16384 / 1024**2, 2)
    assert readings["vm_wired_mb"]["value"] == round(250000 * 16384 / 1024**2, 2)
    assert readings["vm_compressed_mb"]["value"] == round(30000 * 16384 / 1024**2, 2)
    assert readings["vm_pageouts"]["value"] == 42.0
    assert readings["swap_used_mb"]["value"] == 0.0
    assert readings["memory_free_pct"]["value"] == 64.0
    assert readings["gpu_power_w"]["value"] is None
    assert "requires root" in readings["gpu_power_w"]["source"]
