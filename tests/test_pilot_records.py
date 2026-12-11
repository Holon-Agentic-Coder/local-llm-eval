import json
from pathlib import Path

import pytest

from local_llm_eval.pilot.ollama_client import Generation
from local_llm_eval.pilot.records import Cell, Context, build_record, generation_metrics, model_section
from local_llm_eval.result_record import validate_record

FIXTURES = Path(__file__).parent / "fixtures" / "ollama"
MODEL = "qwen3.5:35b-a3b-coding-nvfp4"
HOST = {
    "envelope_id": "Mac17,6-128gb-wired0",
    "machine_model": "Mac17,6",
    "chip": "Apple M5 Max",
    "ram_gb": 128.0,
    "os_version": "macOS 27.2.1",
    "wired_limit_mb": 0,
    "container_memory_cap_mb": None,
    "thermal_state_at_start": "unknown",
}
DRIVER = {"name": "local-llm-eval scripts/pilot_ollama.py", "version": "b376056", "command": ["uv", "run"]}
ARTEFACT = {"kind": "engine_response", "path": "artifacts/pilot/x/response.json", "sha256": "0" * 64}


def fixture(name):
    return json.loads((FIXTURES / name).read_text())


def cell(cache_state="cold"):
    return Cell(MODEL, "prompt", "pilot/readme_summary", "pilot_cold_then_warm", 256, 7, cache_state, 2)


def context():
    return Context(HOST, "0.40.21", ["ollama", "serve"], DRIVER, "2026-12-11T03:28:05Z")


def generation(name, ttft_s: float | None = 1.306413):
    return Generation(final=fixture(name), text="- The project evaluates", ttft_s=ttft_s)


def section(loaded=True):
    return model_section(
        MODEL, fixture("tag.json"), fixture("show_subset.json"), fixture("running.json") if loaded else None
    )


def record(cache_state="cold", response="response_cold.json", failure=None):
    produced = None if failure else generation(response)
    return build_record(
        cell(cache_state), context(), section(), produced, failure, 0.0, fixture("running.json"), [ARTEFACT]
    )


def test_model_section_names_the_pack_and_leaves_unknowns_null():
    model = section()
    assert model["pack_repo"] == f"registry.ollama.ai/library/{MODEL}"
    assert model["pack_revision"] == fixture("tag.json")["digest"]
    assert (model["base_repo"], model["base_revision"]) == (None, None)
    assert model["payload"] == {"mtp_heads": None, "vision": True, "side_tables": None}
    assert (model["format"], model["quant_scheme"], model["resident_gb"]) == ("safetensors", "nvfp4", 22.03)


def test_model_section_without_a_loaded_model_has_no_resident_size():
    assert section(loaded=False)["resident_gb"] is None


def test_bits_per_weight_is_derived_from_size_and_parameter_count():
    tag = fixture("tag.json")
    expected = round(tag["size"] * 8 / fixture("show_subset.json")["model_info"]["general.parameter_count"], 3)
    assert section()["bits_per_weight"] == expected


def test_cold_metrics_come_from_the_engine_timings():
    metrics = generation_metrics(generation("response_cold.json"))
    final = fixture("response_cold.json")
    assert metrics["prompt_tokens_evaluated"]["p50"] == final["prompt_eval_count"]
    assert metrics["prefill_tokens_per_s"]["p50"] == round(
        final["prompt_eval_count"] / (final["prompt_eval_duration"] / 1e9), 3
    )
    assert metrics["decode_tokens_per_s"]["p50"] == round(final["eval_count"] / (final["eval_duration"] / 1e9), 3)
    assert metrics["ttft_s"]["p50"] == 1.306413


def test_warm_prefill_rate_counts_only_the_tokens_actually_evaluated():
    final = fixture("response_warm.json")
    metrics = generation_metrics(generation("response_warm.json"))
    evaluated = final["prompt_eval_count"] - final["prompt_eval_cached_count"]
    assert metrics["prompt_tokens_cached"]["p50"] == final["prompt_eval_cached_count"]
    assert metrics["prompt_tokens_evaluated"]["p50"] == evaluated
    assert metrics["prefill_tokens_per_s"]["p50"] == round(evaluated / (final["prompt_eval_duration"] / 1e9), 3)


def test_missing_first_token_leaves_ttft_out():
    assert "ttft_s" not in generation_metrics(generation("response_cold.json", ttft_s=None))


@pytest.mark.parametrize(
    ("cache_state", "response"), [("cold", "response_cold.json"), ("ram_warm", "response_warm.json")]
)
def test_pilot_records_validate(cache_state, response):
    built = record(cache_state, response)
    assert validate_record(built) == []
    assert built["state"] == {"cache_state": cache_state, "round": 2, "repetition": 2}
    assert built["tokens"]["output_produced"] == fixture(response)["eval_count"]


def test_load_failure_becomes_a_failed_record_with_its_reason():
    reason = (FIXTURES / "load_error.txt").read_text().strip()
    built = record(failure=reason)
    assert validate_record(built) == []
    assert built["outcome"] == {"status": "failed", "reason": reason}
    assert built["metrics"] == {}
    assert built["tokens"] == {"prompt_counted": None, "output_produced": None, "output_sha256": None}
