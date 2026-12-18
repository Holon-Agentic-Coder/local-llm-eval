import json
import subprocess
import sys
from pathlib import Path

import pytest

from local_llm_eval.pilot.ollama_client import Generation
from local_llm_eval.pilot.records import Cell, Context, build_record, model_section
from local_llm_eval.result_record import with_record_id
from local_llm_eval.scorecard import load_records, render_scorecard, verify_scorecard_traceability

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "render_scorecard.py"

FIXTURES = Path(__file__).parent / "fixtures" / "ollama"
MODEL = "qwen3.5:35b-a3b-coding-nvfp4"
HOST_M5 = {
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


def _fixture(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def _pilot_record(
    cache_state: str = "cold",
    response: str = "response_cold.json",
    failure: str | None = None,
    suite: str = "raw",
    envelope_id: str = "Mac17,6-128gb-wired0",
) -> dict:
    cell = Cell(MODEL, "prompt", "pilot/readme_summary", "pilot_cold_then_warm", 256, 7, cache_state, 1)
    host = {**HOST_M5, "envelope_id": envelope_id}
    context = Context(host, "0.40.21", ["ollama", "serve"], DRIVER, "2026-12-11T03:28:05Z")
    model = model_section(MODEL, _fixture("tag.json"), _fixture("show_subset.json"), _fixture("running.json"))
    generation = None if failure else Generation(final=_fixture(response), text="hello", ttft_s=1.306413)
    record = build_record(cell, context, model, generation, failure, 0.0, _fixture("running.json"), [ARTEFACT])
    record["workload"]["suite"] = suite
    return with_record_id(record)


def test_scorecard_separates_suites_and_envelopes_without_pooling():
    raw_m5 = _pilot_record(suite="raw", envelope_id="Mac17,6-128gb-wired0")
    raw_m1 = _pilot_record(suite="raw", envelope_id="MacBookPro18,2-64gb-wired0")
    cache_m5 = _pilot_record(cache_state="ram_warm", response="response_warm.json", suite="cache")
    markdown = render_scorecard([raw_m5, raw_m1, cache_m5])

    assert "## Suite: raw" in markdown
    assert "## Suite: cache" in markdown
    assert "## Suite: draft" in markdown
    assert "### Host envelope: `Mac17,6-128gb-wired0`" in markdown
    assert "### Host envelope: `MacBookPro18,2-64gb-wired0`" in markdown
    assert "_No records for this suite._" in markdown


def test_scorecard_prints_caveats_beside_numbers():
    rec = _pilot_record()
    markdown = render_scorecard([rec])

    assert "safetensors/nvfp4" in markdown
    assert "bpw" in markdown
    assert "cache: declared" in markdown
    assert "n=1" in markdown


@pytest.mark.parametrize(
    ("status", "reason"),
    [
        ("failed", "model failed to load: out of memory"),
        ("refused", "interference: omlx (process)"),
        ("incompatible", "ollama does not support placement cache"),
    ],
)
def test_scorecard_shows_failed_refused_and_incompatible_rows_with_reason(status, reason):
    rec = _pilot_record(failure=reason)
    rec["outcome"] = {"status": status, "reason": reason}
    rec = with_record_id(rec)

    markdown = render_scorecard([rec])
    assert status in markdown
    assert reason in markdown
    assert "| — | — | — |" in markdown


def test_scorecard_generation_is_deterministic_across_input_order():
    r1 = _pilot_record(cache_state="cold", response="response_cold.json")
    r2 = _pilot_record(cache_state="ram_warm", response="response_warm.json")
    r3 = _pilot_record(failure="load error")

    first = render_scorecard([r1, r2, r3])
    second = render_scorecard([r3, r1, r2])
    assert first == second


def test_scorecard_rejects_invalid_record():
    bad = _pilot_record()
    bad["record_id"] = "0" * 64
    with pytest.raises(ValueError, match="record_id"):
        render_scorecard([bad])


def test_scorecard_traceability_passes_for_valid_rendered_output():
    records = [
        _pilot_record(cache_state="cold", response="response_cold.json"),
        _pilot_record(cache_state="ram_warm", response="response_warm.json"),
        _pilot_record(failure="load error"),
    ]
    markdown = render_scorecard(records)
    assert verify_scorecard_traceability(markdown, records) == []


def test_scorecard_traceability_fails_when_a_number_cannot_be_traced_to_a_record():
    rec = _pilot_record(cache_state="cold", response="response_cold.json")
    markdown = render_scorecard([rec])
    tampered = markdown.replace("1.306", "9.999", 1)
    assert tampered != markdown

    problems = verify_scorecard_traceability(tampered, [rec])
    assert any("ttft_s" in problem for problem in problems)


def test_scorecard_traceability_fails_when_a_record_is_missing():
    rec = _pilot_record(cache_state="cold", response="response_cold.json")
    markdown = render_scorecard([rec])

    problems = verify_scorecard_traceability(markdown, [])
    assert problems


def test_render_scorecard_cli_reads_jsonl_and_writes_markdown(tmp_path):
    records = [
        _pilot_record(cache_state="cold", response="response_cold.json"),
        _pilot_record(cache_state="ram_warm", response="response_warm.json"),
    ]
    jsonl_path = tmp_path / "records.jsonl"
    jsonl_path.write_text("\n".join(json.dumps(r) for r in records) + "\n", encoding="utf-8")
    out_path = tmp_path / "scorecard.md"

    result = subprocess.run(
        [sys.executable, str(SCRIPT), str(jsonl_path), "--out", str(out_path)],
        check=False,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    rendered = out_path.read_text(encoding="utf-8")
    assert rendered == render_scorecard(load_records([jsonl_path]))
    assert verify_scorecard_traceability(rendered, records) == []
