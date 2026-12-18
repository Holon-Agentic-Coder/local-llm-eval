import re
import subprocess
from collections.abc import Callable
from typing import Any

CommandRunner = Callable[[list[str]], str]
BYTES_PER_GB = 1024**3
SWAP_USED_RE = re.compile(r"used\s*=\s*([0-9]+(?:\.[0-9]+)?)\s*([KMG]?)", re.IGNORECASE)
LOAD_AVG_RE = re.compile(r"\{\s*([0-9]+(?:\.[0-9]+)?)")
SWAP_UNITS = {"": 1 / 1024**2, "K": 1 / 1024, "M": 1.0, "G": 1024.0}


def _default_run(cmd: list[str]) -> str:
    return subprocess.check_output(cmd, text=True).strip()


def _optional_sysctl(run: CommandRunner, key: str) -> str | None:
    try:
        return run(["sysctl", "-n", key]).strip()
    except (subprocess.CalledProcessError, FileNotFoundError):
        return None


def parse_swap_used_mb(text: str) -> float:
    match = SWAP_USED_RE.search(text)
    if not match:
        raise ValueError(f"cannot parse swap used from: {text!r}")
    amount = float(match.group(1))
    unit = match.group(2).upper()
    return round(amount * SWAP_UNITS[unit], 2)


def parse_load_avg_1m(text: str) -> float | None:
    match = LOAD_AVG_RE.search(text)
    return float(match.group(1)) if match else None


def capture_host_envelope(run: CommandRunner = _default_run) -> dict[str, Any]:
    machine_model = run(["sysctl", "-n", "hw.model"])
    chip = run(["sysctl", "-n", "machdep.cpu.brand_string"])
    memsize_bytes = int(run(["sysctl", "-n", "hw.memsize"]))
    ram_gb = round(memsize_bytes / BYTES_PER_GB, 1)
    os_product = run(["sw_vers", "-productVersion"])
    wired_raw = _optional_sysctl(run, "iogpu.wired_limit_mb")
    wired_limit_mb = int(wired_raw) if wired_raw and wired_raw.isdigit() else None
    swap_raw = _optional_sysctl(run, "vm.swapusage")
    load_raw = _optional_sysctl(run, "vm.loadavg")
    ram_tag = int(ram_gb) if ram_gb.is_integer() else ram_gb
    wired_tag = wired_limit_mb if wired_limit_mb is not None else "default"
    return {
        "envelope_id": f"{machine_model}-{ram_tag}gb-wired{wired_tag}",
        "machine_model": machine_model,
        "chip": chip,
        "ram_gb": ram_gb,
        "os_version": f"macOS {os_product}",
        "wired_limit_mb": wired_limit_mb,
        "container_memory_cap_mb": None,
        "thermal_state_at_start": "unknown",
        "swap_used_mb": parse_swap_used_mb(swap_raw) if swap_raw else None,
        "load_avg_1m": parse_load_avg_1m(load_raw) if load_raw else None,
    }


def record_host_section(envelope: dict[str, Any]) -> dict[str, Any]:
    keys = (
        "envelope_id",
        "machine_model",
        "chip",
        "ram_gb",
        "os_version",
        "wired_limit_mb",
        "container_memory_cap_mb",
        "thermal_state_at_start",
    )
    return {key: envelope[key] for key in keys}
