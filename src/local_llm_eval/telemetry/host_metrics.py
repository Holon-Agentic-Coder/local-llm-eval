import re
import subprocess
from collections.abc import Callable
from typing import Any

from local_llm_eval.telemetry.host_envelope import parse_swap_used_mb

CommandRunner = Callable[[list[str]], str]
PAGE_SIZE_RE = re.compile(r"page size of (\d+) bytes")
VM_STAT_LINE_RE = re.compile(r'^"?([^":]+)"?:\s+(\d+)\.')
PRESSURE_FREE_RE = re.compile(r"System-wide memory free percentage:\s*(\d+)%")
BYTES_PER_MB = 1024**2


def _default_run(cmd: list[str]) -> str:
    return subprocess.check_output(cmd, text=True).strip()


def parse_vm_stat(text: str) -> dict[str, float]:
    page_match = PAGE_SIZE_RE.search(text)
    page_size = int(page_match.group(1)) if page_match else 16384
    counts: dict[str, int] = {}
    for line in text.splitlines():
        match = VM_STAT_LINE_RE.match(line.strip())
        if match:
            counts[match.group(1).strip()] = int(match.group(2))

    def to_mb(pages: int) -> float:
        return round(pages * page_size / BYTES_PER_MB, 2)

    return {
        "vm_free_mb": to_mb(counts.get("Pages free", 0)),
        "vm_wired_mb": to_mb(counts.get("Pages wired down", 0)),
        "vm_compressed_mb": to_mb(counts.get("Pages occupied by compressor", 0)),
        "vm_pageouts": float(counts.get("Pageouts", 0)),
    }


def parse_memory_pressure(text: str) -> float | None:
    match = PRESSURE_FREE_RE.search(text)
    return float(match.group(1)) if match else None


def _reading(unit: str, value: float | None, source: str) -> dict[str, Any]:
    return {"unit": unit, "value": value, "source": source}


def collect_host_metrics(run: CommandRunner = _default_run, include_root: bool = False) -> dict[str, dict[str, Any]]:
    vm = parse_vm_stat(run(["vm_stat"]))
    swap_mb = parse_swap_used_mb(run(["sysctl", "vm.swapusage"]))
    free_pct = parse_memory_pressure(run(["memory_pressure"]))
    readings: dict[str, dict[str, Any]] = {
        "vm_free_mb": _reading("MB", vm["vm_free_mb"], "vm_stat"),
        "vm_wired_mb": _reading("MB", vm["vm_wired_mb"], "vm_stat"),
        "vm_compressed_mb": _reading("MB", vm["vm_compressed_mb"], "vm_stat"),
        "vm_pageouts": _reading("pages", vm["vm_pageouts"], "vm_stat"),
        "swap_used_mb": _reading("MB", swap_mb, "sysctl vm.swapusage"),
        "memory_free_pct": _reading("percent", free_pct, "memory_pressure"),
    }
    if not include_root:
        readings["gpu_power_w"] = _reading("W", None, "powermetrics (requires root; disabled)")
        readings["memory_bandwidth_gb_s"] = _reading("GB/s", None, "powermetrics (requires root; disabled)")
    return readings
