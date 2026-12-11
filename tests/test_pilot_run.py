import json
from argparse import Namespace
from pathlib import Path

import pytest

from local_llm_eval.pilot.ollama_client import Generation, OllamaError
from local_llm_eval.pilot.records import Context
from local_llm_eval.pilot.run import pilot_model, read_host, swap_used_mb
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
    def __init__(self, failure=None):
        self.failure = failure
        self.loaded = False
        self.calls = []

    def tags(self):
        return [fixture("tag.json")]

    def show(self, model):
        return fixture("show_subset.json")

    def running(self):
        return [fixture("running.json")] if self.loaded else []

    def unload(self, model):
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


def test_a_model_that_is_not_pulled_stops_the_pilot(tmp_path):
    with pytest.raises(SystemExit, match="is not pulled"):
        list(pilot_model(FakeOllama(), arguments(tmp_path, model="absent:latest"), context, run))
