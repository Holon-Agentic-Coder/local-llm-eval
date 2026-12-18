import argparse
import hashlib
import json
import re
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any

from local_llm_eval.pilot.model_lifecycle import (
    acquire,
    free_disk_bytes,
    lifecycle_log,
    registry_fetch,
    release,
    utc_now,
)
from local_llm_eval.pilot.ollama_client import Generation, OllamaClient, OllamaError, OllamaPort
from local_llm_eval.pilot.records import Cell, Context, build_record, model_section
from local_llm_eval.result_record import validate_record

Json = dict[str, Any]
Runner = Callable[[list[str]], str]

SWAP_USED = re.compile(r"used = ([0-9.]+)M")


def run_command(argv: list[str]) -> str:
    return subprocess.run(argv, check=True, capture_output=True, text=True).stdout.strip()


def read_host(run: Runner) -> Json:
    machine_model = run(["sysctl", "-n", "hw.model"])
    ram_gb = int(run(["sysctl", "-n", "hw.memsize"])) / 2**30
    wired_limit_mb = int(run(["sysctl", "-n", "iogpu.wired_limit_mb"]))
    return {
        "envelope_id": f"{machine_model}-{ram_gb:g}gb-wired{wired_limit_mb}",
        "machine_model": machine_model,
        "chip": run(["sysctl", "-n", "machdep.cpu.brand_string"]),
        "ram_gb": ram_gb,
        "os_version": "macOS " + run(["sw_vers", "-productVersion"]),
        "wired_limit_mb": wired_limit_mb,
        "container_memory_cap_mb": None,
        "thermal_state_at_start": "unknown",
    }


def swap_used_mb(run: Runner) -> float:
    match = SWAP_USED.search(run(["sysctl", "-n", "vm.swapusage"]))
    if match is None:
        raise RuntimeError("sysctl vm.swapusage reported no used figure")
    return float(match.group(1))


def source_revision(run: Runner) -> str:
    revision = run(["git", "rev-parse", "HEAD"])
    return revision + ("-dirty" if run(["git", "status", "--porcelain"]) else "")


def write_artefact(directory: Path, name: str, content: str, kind: str) -> Json:
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / name
    path.write_text(content, encoding="utf-8")
    return {"kind": kind, "path": path.as_posix(), "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}


def measure(client: OllamaPort, cell: Cell, run: Runner) -> tuple[Generation | None, str | None, float, Json | None]:
    swap_before = swap_used_mb(run)
    generation, failure = None, None
    try:
        generation = client.generate(cell.model, cell.prompt, cell.options())
    except OllamaError as error:
        failure = str(error)
    loaded = next((entry for entry in client.running() if entry["name"] == cell.model), None)
    return generation, failure, round(swap_used_mb(run) - swap_before, 2), loaded


def cell_artefacts(directory: Path, generation: Generation | None, failure: str | None) -> list[Json]:
    if generation is None:
        return [write_artefact(directory, "error.txt", f"{failure}\n", "engine_error")]
    return [
        write_artefact(directory, "response.json", json.dumps(generation.final, indent=2) + "\n", "engine_response"),
        write_artefact(directory, "output.txt", generation.text, "engine_output"),
    ]


def pilot_model(client: OllamaPort, args: argparse.Namespace, context_for: Callable[[], Context], run: Runner):
    tag = next((entry for entry in client.tags() if entry["name"] == args.model_name), None)
    if tag is None:
        raise RuntimeError(f"{args.model_name} is not present although the run acquired it")
    show = client.show(args.model_name)
    prompt = args.instruction + "\n\n" + Path(args.prompt_file).read_text(encoding="utf-8")
    model_directory = args.run_directory / re.sub(r"[^A-Za-z0-9._-]", "_", args.model_name)
    for round_number in range(1, args.rounds + 1):
        client.unload(args.model_name)
        for cache_state in ("cold", "ram_warm"):
            cell = Cell(
                model=args.model_name,
                prompt=prompt,
                corpus_slice=args.corpus_slice,
                scenario="pilot_cold_then_warm",
                output_tokens=args.output_tokens,
                seed=args.seed,
                cache_state=cache_state,
                round=round_number,
            )
            generation, failure, swap_delta_mb, loaded = measure(client, cell, run)
            artefacts = cell_artefacts(model_directory / f"round_{round_number}_{cache_state}", generation, failure)
            model = model_section(args.model_name, tag, show, loaded)
            yield build_record(cell, context_for(), model, generation, failure, swap_delta_mb, loaded, artefacts)
            if failure:
                return
    client.unload(args.model_name)


# why: dependency-injected disk/registry probes keep model lifecycle tests hermetic.
def run_model(  # noqa: PLR0913
    client: OllamaPort,
    args: argparse.Namespace,
    context_for: Callable[[], Context],
    run: Runner,
    log: Callable[..., None],
    free_bytes: Callable[[], int] | None = None,
    fetch: Callable[[str], Json] = registry_fetch,
) -> list[Json]:
    disk = free_bytes or (lambda: free_disk_bytes(args.out))
    lease = acquire(client, args.model_name, log, disk, fetch)
    try:
        return list(pilot_model(client, args, context_for, run))
    finally:
        release(client, lease, log, disk)


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="pilot_ollama")
    parser.add_argument("models", nargs="+")
    parser.add_argument("--rounds", type=int, default=5)
    parser.add_argument("--output-tokens", type=int, default=256)
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--prompt-file", default="README.md")
    parser.add_argument("--instruction", default="Summarise the following README in five bullet points.")
    parser.add_argument("--corpus-slice", default="pilot/readme_summary")
    parser.add_argument("--launch-line", default="ollama serve")
    parser.add_argument("--base-url", default="http://localhost:11434")
    parser.add_argument("--out", type=Path, default=Path("artifacts/pilot"))
    return parser.parse_args(argv)


def main(argv: list[str], run: Runner = run_command) -> int:
    args = parse_args(argv)
    client = OllamaClient(base_url=args.base_url)
    host, engine_version = read_host(run), client.version()
    driver = {
        "name": "local-llm-eval scripts/pilot_ollama.py",
        "version": source_revision(run),
        "command": ["uv", "run", "python", "scripts/pilot_ollama.py", *argv],
    }
    args.run_directory = args.out / utc_now().replace(":", "-")
    args.run_directory.mkdir(parents=True, exist_ok=True)
    log = lifecycle_log(args.run_directory / "model_lifecycle.jsonl")

    def context_for() -> Context:
        return Context(host, engine_version, args.launch_line.split(), driver, utc_now())

    records = []
    for model_name in args.models:
        args.model_name = model_name
        records.extend(run_model(client, args, context_for, run, log))
    records_path = args.run_directory / "records.jsonl"
    records_path.write_text("".join(json.dumps(record, sort_keys=True) + "\n" for record in records), encoding="utf-8")
    problems = {record["record_id"]: validate_record(record) for record in records}
    for record in records:
        state, outcome = record["state"], record["outcome"]
        print(
            record["model"]["pack_repo"],
            state["round"],
            state["cache_state"],
            outcome["status"],
            outcome["reason"] or "",
        )
    invalid = {record_id: found for record_id, found in problems.items() if found}
    print(f"{len(records)} records, {len(invalid)} invalid -> {records_path}")
    for record_id, found in invalid.items():
        print(record_id, *found, sep="\n  ")
    return 1 if invalid else 0
