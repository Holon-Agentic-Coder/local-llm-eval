import json
from argparse import Namespace
from pathlib import Path

import pytest

from local_llm_eval.pilot.model_lifecycle import acquire, lifecycle_log, registry_model_bytes
from local_llm_eval.pilot.ollama_client import Generation, OllamaError
from local_llm_eval.pilot.records import Context
from local_llm_eval.pilot.run import pilot_model, read_host, run_model, swap_used_mb
from local_llm_eval.result_record import validate_record

FIXTURES = Path(__file__).parent / "fixtures" / "ollama"
MODEL = "qwen3.5:35b-a3b-coding-nvfp4"
SYSCTL = {
    ("sysctl", "-n", "hw.model"): "Mac17,6",
    ("sysctl", "-n", "hw.memsize"): "137438953472",
    ("sysctl", "-n", "iogpu.wired_limit_mb"): "0",
    ("sysctl", "-n", "machdep.cpu.brand_string"): "Apple M5 Max",
    ("sw_vers", "-productVersion"): "27.2.1",
    ("sysctl", "-n", "vm.swapusage"): "total = 2048.00M  used = 112.25M  free = 1935.75M  (encrypted)",
}


def fixture(name):
    return json.loads((FIXTURES / name).read_text())


def run(argv):
    return SYSCTL[tuple(argv)]


class FakeOllama:
    def __init__(self, failure=None, present=True):
        self.failure = failure
        self.present = present
        self.loaded = False
        self.calls = []

    def version(self):
        return "0.40.21"

    def tags(self):
        return [fixture("tag.json")] if self.present else []

    def pull(self, model):
        self.calls.append("pull")
        self.present = True

    def delete(self, model):
        self.calls.append("delete")
        self.present = False

    def show(self, model):
        return fixture("show_subset.json")

    def running(self):
        return [fixture("running.json")] if self.loaded else []

    def unload(self, model, settle_s: float = 30):
        self.calls.append("unload")
        self.loaded = False

    def generate(self, model, prompt, options):
        self.calls.append("generate")
        if self.failure:
            raise OllamaError(self.failure)
        name = "response_warm.json" if self.loaded else "response_cold.json"
        self.loaded = True
        return Generation(final=fixture(name), text="- The project evaluates", ttft_s=0.5)


def arguments(tmp_path, model=MODEL, rounds=2):
    prompt_file = tmp_path / "prompt.md"
    prompt_file.write_text("# local-llm-eval\n")
    return Namespace(
        model_name=model,
        rounds=rounds,
        output_tokens=256,
        seed=7,
        prompt_file=prompt_file,
        instruction="Summarise.",
        corpus_slice="pilot/readme_summary",
        run_directory=tmp_path / "run",
        out=tmp_path / "out",
    )


def context():
    return Context(
        read_host(run),
        "0.40.21",
        ["ollama", "serve"],
        {"name": "d", "version": "v", "command": ["c"]},
        "2026-12-11T03:28:05Z",
    )


def test_read_host_builds_the_envelope_from_sysctl():
    host = read_host(run)
    assert host["envelope_id"] == "Mac17,6-128gb-wired0"
    assert (host["ram_gb"], host["wired_limit_mb"], host["os_version"]) == (128.0, 0, "macOS 27.2.1")
    assert host["thermal_state_at_start"] == "unknown"


def test_swap_used_is_parsed_in_megabytes():
    assert swap_used_mb(run) == 112.25


def test_swap_without_a_used_figure_is_an_error():
    with pytest.raises(RuntimeError, match="no used figure"):
        swap_used_mb(lambda argv: "unavailable")


def test_each_round_unloads_then_runs_cold_and_warm(tmp_path):
    ollama = FakeOllama()
    records = list(pilot_model(ollama, arguments(tmp_path), context, run))
    states = [(record["state"]["round"], record["state"]["cache_state"]) for record in records]
    assert states == [(1, "cold"), (1, "ram_warm"), (2, "cold"), (2, "ram_warm")]
    assert ollama.calls == ["unload", "generate", "generate", "unload", "generate", "generate", "unload"]
    assert all(validate_record(record) == [] for record in records)


def test_artefacts_are_written_and_hashed(tmp_path):
    record = next(pilot_model(FakeOllama(), arguments(tmp_path, rounds=1), context, run))
    paths = [Path(artefact["path"]) for artefact in record["artefacts"]]
    assert [path.name for path in paths] == ["response.json", "output.txt"]
    assert all(path.is_file() for path in paths)


def test_a_load_failure_stops_the_model_after_one_failed_record(tmp_path):
    records = list(pilot_model(FakeOllama(failure="HTTP 500: load failed"), arguments(tmp_path), context, run))
    assert [record["outcome"] for record in records] == [{"status": "failed", "reason": "HTTP 500: load failed"}]
    assert validate_record(records[0]) == []
    assert Path(records[0]["artefacts"][0]["path"]).read_text() == "HTTP 500: load failed\n"


def log_lines(tmp_path):
    path = tmp_path / "run" / "model_lifecycle.jsonl"
    return [json.loads(line) for line in path.read_text().splitlines()] if path.is_file() else []


def recorded_fetch(url):
    return {"layers": [{"size": 37 * 10**9}]}


def collect(tmp_path, ollama, free=400 * 10**9, model=MODEL):
    events = []

    def log(event, **fields):
        events.append({"event": event, **fields})

    records = run_model(
        ollama, arguments(tmp_path, model=model), context, run, log, free_bytes=lambda: free, fetch=recorded_fetch
    )
    return records, events


def test_a_missing_model_is_pulled_and_kept_when_the_disk_has_room(tmp_path):
    ollama = FakeOllama(present=False)
    records, events = collect(tmp_path, ollama)
    assert records and all(validate_record(record) == [] for record in records)
    assert "pull" in ollama.calls and "delete" not in ollama.calls
    assert [event["event"] for event in events] == [
        "download_started",
        "download_finished",
        "retained",
    ]
    assert events[1]["digest"] == fixture("tag.json")["digest"]


def run_after_download_tightens_disk(tmp_path, ollama):
    state = {"free": 100 * 10**9}
    events = []

    def log(event, **fields):
        events.append({"event": event, **fields})

    original_pull = ollama.pull

    def pull(model):
        original_pull(model)
        state["free"] = 2 * 10**9

    ollama.pull = pull
    records = run_model(
        ollama, arguments(tmp_path), context, run, log, free_bytes=lambda: state["free"], fetch=recorded_fetch
    )
    return records, events


def test_a_fetched_model_is_removed_when_the_disk_cannot_spare_it(tmp_path):
    ollama = FakeOllama(present=False)
    records, events = run_after_download_tightens_disk(tmp_path, ollama)
    assert records and "delete" in ollama.calls
    assert [event["event"] for event in events] == [
        "download_started",
        "download_finished",
        "cleanup_finished",
    ]


def test_a_model_the_user_already_has_is_never_pulled_or_deleted(tmp_path):
    ollama = FakeOllama()
    _, events = collect(tmp_path, ollama)
    assert "pull" not in ollama.calls and "delete" not in ollama.calls
    assert [event["event"] for event in events] == ["kept"]


def test_cleanup_runs_even_when_the_model_fails_to_load(tmp_path):
    ollama = FakeOllama(failure="HTTP 500: load failed", present=False)
    records, events = run_after_download_tightens_disk(tmp_path, ollama)
    assert records[0]["outcome"]["status"] == "failed"
    assert "delete" in ollama.calls
    assert events[-1]["event"] == "cleanup_finished"


def test_a_download_is_refused_when_free_space_cannot_cover_it(tmp_path):
    ollama = FakeOllama(present=False)

    def fetch(url):
        return {"layers": [{"size": 390 * 10**9}]}

    with pytest.raises(SystemExit, match="refusing to download"):
        acquire(ollama, MODEL, lambda event, **fields: None, lambda: 10**9, fetch)
    assert "pull" not in ollama.calls


def test_the_lifecycle_log_appends_one_json_line_per_event(tmp_path):
    log = lifecycle_log(tmp_path / "run" / "model_lifecycle.jsonl")
    log("download_started", model=MODEL, size_bytes=37)
    log("cleanup_finished", model=MODEL)
    rows = log_lines(tmp_path)
    assert [row["event"] for row in rows] == ["download_started", "cleanup_finished"]
    assert all(row["created_at"].endswith("Z") and row["model"] == MODEL for row in rows)


def test_the_registry_probe_sums_the_manifest_layers():
    def fetch(url):
        return {"layers": [{"size": 5}, {"size": 3}]}

    assert registry_model_bytes("qwen4:35b-a3b", fetch) == 8


def test_a_registry_probe_failure_refuses_the_download():
    def fetch(url):
        raise OllamaError("HTTP 404: manifest unknown")

    with pytest.raises(SystemExit, match="refusing to download an unverified size"):
        acquire(FakeOllama(present=False), MODEL, lambda event, **fields: None, lambda: 10**12, fetch)
