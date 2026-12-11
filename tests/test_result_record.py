import copy
import json

import pytest
from jsonschema import Draft202012Validator

from local_llm_eval.result_record import (
    compute_record_id,
    load_schema,
    validate_record,
    with_record_id,
)

SHA = "0" * 64
REVISION = "db52dc24903bf37cbaa30fa53a3b0777fae4cc90"


def distribution(p50, p95, p99):
    return {"unit": "tokens/s", "n": 5, "p50": p50, "p95": p95, "p99": p99, "mean": p50, "stddev": 1.5}


def record_shape():
    return {
        "schema_version": 1,
        "created_at": "2026-12-11T03:00:00Z",
        "host": {
            "envelope_id": "m5-max-128gb-wired-96g",
            "machine_model": "Mac17,1",
            "chip": "Apple M5 Max",
            "ram_gb": 128,
            "os_version": "macOS 27.1",
            "wired_limit_mb": 98304,
            "container_memory_cap_mb": None,
            "thermal_state_at_start": "nominal",
        },
        "engine": {
            "name": "llama.cpp",
            "version": "b9120",
            "revision": REVISION,
            "launch_line": ["llama-server", "-m", "model.gguf", "--port", "8080"],
            "configuration": "defaults",
        },
        "model": {
            "base_repo": "Qwen/Qwen4-35B-A3B",
            "base_revision": REVISION,
            "pack_repo": "ggml-org/Qwen4-35B-A3B-GGUF",
            "pack_revision": REVISION,
            "format": "gguf",
            "quant_scheme": "Q4_K_M",
            "bits_per_weight": 4.85,
            "resident_gb": 21.2,
            "disk_gb": 21.0,
            "payload": {"mtp_heads": True, "vision": False, "side_tables": False},
        },
        "cache": {
            "layer": "engine-native",
            "kind": "engine_native",
            "capability": "probed",
            "lossy": False,
            "settings": {"cache_type_k": "f16", "cache_type_v": "f16"},
        },
        "draft": {"source": "none", "artefact_repo": None, "artefact_revision": None, "depth": None},
        "workload": {
            "suite": "raw",
            "scenario": "prefill_isolated",
            "corpus_slice": "agent_sessions/v1/long_prefix",
            "concurrency": 1,
            "input_tokens": 8192,
            "output_tokens": 1,
            "sampling": {"temperature": 0, "top_p": 1, "seed": 7, "ignore_eos": "not_requested"},
        },
        "driver": {"name": "aiperf", "version": "0.14.0", "command": ["aiperf", "profile"]},
        "state": {"cache_state": "cold", "round": 1, "repetition": 1},
        "outcome": {"status": "ok", "reason": None},
        "tokens": {"prompt_counted": 8190, "output_produced": 1, "output_sha256": SHA},
        "metrics": {"prefill_tokens_per_s": distribution(1800.0, 1850.0, 1870.0)},
        "hardware": {"swap_delta_mb": {"unit": "MB", "value": 0, "source": "vm_stat"}},
        "quality": None,
        "artefacts": [{"kind": "driver_output", "path": "artifacts/run-1/profile.json", "sha256": SHA}],
    }


def finished(shape):
    return with_record_id(shape)


def changed(**edits):
    shape = record_shape()
    for path, value in edits.items():
        *parents, leaf = path.split("__")
        target = shape
        for key in parents:
            target = target[key]
        target[leaf] = value
    return finished(shape)


def test_schema_is_a_valid_draft_2020_12_schema():
    Draft202012Validator.check_schema(load_schema(1))


def test_complete_record_passes():
    assert validate_record(finished(record_shape())) == []


def test_record_survives_a_json_round_trip():
    record = finished(record_shape())
    assert validate_record(json.loads(json.dumps(record))) == []


def test_unknown_schema_version_is_refused():
    assert validate_record(changed(schema_version=3)) == [
        "schema_version: unsupported value 3; known versions are [1, 2]"
    ]


def test_missing_section_is_reported_by_location():
    shape = record_shape()
    del shape["host"]
    assert validate_record(finished(shape)) == ["<record>: 'host' is a required property"]


def test_undeclared_field_is_refused():
    problems = validate_record(changed(engine__build_flags=["-DGGML_METAL=ON"]))
    assert problems == ["engine: Additional properties are not allowed ('build_flags' was unexpected)"]


@pytest.mark.parametrize("created_at", ["2026-12-11T14:00:00+11:00", "2026-12-11 03:00:00Z", "2026-12-11"])
def test_created_at_must_be_utc_with_z(created_at):
    assert validate_record(changed(created_at=created_at))[0].startswith("created_at:")


def test_tampered_content_breaks_the_record_id():
    record = finished(record_shape())
    record["metrics"]["prefill_tokens_per_s"]["p50"] = 9999.0
    record["metrics"]["prefill_tokens_per_s"]["p95"] = 9999.0
    record["metrics"]["prefill_tokens_per_s"]["p99"] = 9999.0
    assert validate_record(record) == ["record_id: does not match the sha256 of the record content"]


def test_record_id_ignores_its_own_value_and_key_order():
    shape = record_shape()
    reordered = dict(reversed(list(copy.deepcopy(shape).items())))
    assert compute_record_id(shape) == compute_record_id({**reordered, "record_id": SHA})


def test_ok_record_with_a_reason_is_refused():
    assert validate_record(changed(outcome__reason="slow")) == ["outcome/reason: must be null when status is ok"]


@pytest.mark.parametrize("status", ["refused", "failed", "incompatible"])
def test_unsuccessful_record_needs_a_reason(status):
    assert validate_record(changed(outcome__status=status, metrics={})) == [
        f"outcome/reason: required when status is {status}"
    ]


def test_refused_record_is_kept_with_its_reason_and_no_metrics():
    record = changed(outcome__status="refused", outcome__reason="context 262144 exceeds n_ctx_train", metrics={})
    assert validate_record(record) == []


def test_ok_record_needs_a_metric():
    assert validate_record(changed(metrics={})) == ["metrics: an ok record carries at least one metric"]


def test_lossy_cache_without_quality_is_refused():
    record = changed(cache__kind="representation", cache__lossy=True)
    assert validate_record(record) == ["quality: required when the cache is lossy and the outcome is ok"]


def test_lossy_cache_with_quality_passes():
    quality = {"method": "perplexity_delta", "baseline_record_id": SHA, "delta": 0.02, "floor": 0.05, "passed": True}
    record = changed(cache__kind="representation", cache__lossy=True, quality=quality)
    assert validate_record(record) == []


def test_no_cache_cannot_be_lossy():
    record = changed(cache__kind="none", cache__lossy=True, quality=None, outcome__status="failed", outcome__reason="x")
    assert validate_record(record) == ["cache/lossy: a record with no cache cannot be lossy"]


def test_no_draft_carries_no_artefact():
    record = changed(draft__artefact_repo="RadixArk/Qwen4-35B-A3B-Dflash2")
    assert validate_record(record) == ["draft: artefact and depth must be null when the source is none"]


def test_draft_model_needs_a_pinned_artefact():
    record = changed(draft__source="dflash2", draft__depth=4)
    assert validate_record(record) == ["draft: source dflash2 needs artefact_repo and artefact_revision"]


def test_native_mtp_needs_no_separate_artefact():
    assert validate_record(changed(draft__source="native_mtp", draft__depth=2)) == []


def test_percentiles_out_of_order_are_refused():
    record = changed(metrics={"decode_tokens_per_s": distribution(60.0, 55.0, 70.0)})
    assert validate_record(record) == ["metrics/decode_tokens_per_s: percentiles must satisfy p50 <= p95 <= p99"]


def test_metric_names_are_snake_case():
    record = changed(metrics={"TTFT-ms": distribution(1.0, 2.0, 3.0)})
    assert validate_record(record)[0].startswith("metrics:")


def version_two(**edits):
    shape = record_shape()
    shape["schema_version"] = 2
    shape["engine"]["revision"] = None
    shape["model"]["base_repo"] = None
    shape["model"]["base_revision"] = None
    shape["model"]["payload"] = {"mtp_heads": None, "vision": True, "side_tables": None}
    shape["workload"]["input_tokens"] = None
    shape.update(edits)
    return finished(shape)


def test_version_two_accepts_what_an_engine_cannot_report():
    assert validate_record(version_two()) == []


def test_version_one_still_refuses_unknown_revisions():
    problems = validate_record(changed(engine__revision=None))
    assert problems == ["engine/revision: None is not of type 'string'"]


def test_version_two_keeps_the_cross_field_rules():
    record = version_two(outcome={"status": "failed", "reason": None}, metrics={})
    assert validate_record(record) == ["outcome/reason: required when status is failed"]
