import json
import subprocess
import time
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from local_llm_eval.engines.registry import ENGINES, Engine

Json = dict[str, Any]

RUNNING = "running"
PROCESS = "process"
ABSENT = "absent"

ProcessFinder = Callable[[str], list[str]]
HttpGet = Callable[[str], Json]
Sleep = Callable[[float], None]


@dataclass(frozen=True)
class Outcome:
    engine: str
    status: str
    detail: str
    exit_code: int | None = None


def found_processes(pattern: str) -> list[str]:
    result = subprocess.run(["pgrep", "-f", pattern], capture_output=True, text=True)
    return [line for line in result.stdout.splitlines() if line]


def http_json(url: str) -> Json:
    with urllib.request.urlopen(url, timeout=5) as response:
        return json.loads(response.read() or b"{}")


def engine_state(engine: Engine, processes: ProcessFinder = found_processes, http_get: HttpGet = http_json) -> str:
    if engine.status_url is not None:
        try:
            http_get(engine.status_url)
            return RUNNING
        except OSError:
            pass
    if any(processes(pattern) for pattern in engine.processes):
        return PROCESS
    return ABSENT


def interference(
    target: Engine,
    engines: tuple[Engine, ...] = ENGINES,
    processes: ProcessFinder = found_processes,
    http_get: HttpGet = http_json,
) -> list[tuple[str, str]]:
    found = []
    for engine in engines:
        if engine.name == target.name:
            continue
        state = engine_state(engine, processes, http_get)
        if state != ABSENT:
            found.append((engine.name, state))
    return found


# why: dependency-injected host probes and clock keep sequencer tests hermetic.
def run_sequentially(  # noqa: PLR0913
    names: list[str],
    run_engine: Callable[[Engine], Outcome],
    engines: tuple[Engine, ...] = ENGINES,
    processes: ProcessFinder = found_processes,
    http_get: HttpGet = http_json,
    wait_s: float = 0.0,
    poll_s: float = 5.0,
    sleep: Sleep = time.sleep,
    monotonic: Callable[[], float] = time.monotonic,
) -> list[Outcome]:
    outcomes = []
    for name in names:
        engine = next((entry for entry in engines if entry.name == name), None)
        if engine is None:
            known = ", ".join(entry.name for entry in engines)
            outcomes.append(Outcome(name, "refused", f"unknown engine; known engines are {known}"))
            continue
        busy = interference(engine, engines, processes, http_get)
        deadline = monotonic() + wait_s
        while busy and monotonic() < deadline:
            sleep(poll_s)
            busy = interference(engine, engines, processes, http_get)
        if busy:
            detail = "interference: " + ", ".join(f"{who} ({state})" for who, state in busy)
            outcomes.append(Outcome(name, "refused", detail))
            continue
        outcomes.append(run_engine(engine))
    return outcomes
