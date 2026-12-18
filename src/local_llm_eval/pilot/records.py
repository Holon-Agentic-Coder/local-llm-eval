from dataclasses import dataclass
from typing import Any

from local_llm_eval.pilot.ollama_client import Generation, sha256_text
from local_llm_eval.result_record import with_record_id

Json = dict[str, Any]

NANOSECONDS = 1e9
BYTES_PER_GB = 1e9
BYTES_PER_MB = 1e6
SCHEMA_VERSION = 2


@dataclass(frozen=True)
class Cell:
    model: str
    prompt: str
    corpus_slice: str
    scenario: str
    output_tokens: int
    seed: int
    cache_state: str
    round: int

    def options(self) -> Json:
        return {"temperature": 0, "top_p": 1, "seed": self.seed, "num_predict": self.output_tokens}


@dataclass(frozen=True)
class Context:
    host: Json
    engine_version: str
    launch_line: list[str]
    driver: Json
    created_at: str


def distribution(value: float, unit: str) -> Json:
    return {"unit": unit, "n": 1, "p50": value, "p95": value, "p99": value, "mean": value, "stddev": 0}


def model_section(model: str, tag: Json, show: Json, loaded: Json | None) -> Json:
    details = tag["details"]
    parameter_count = show.get("model_info", {}).get("general.parameter_count")
    return {
        "base_repo": None,
        "base_revision": None,
        "pack_repo": f"registry.ollama.ai/library/{model}",
        "pack_revision": tag["digest"],
        "format": details["format"],
        "quant_scheme": details["quantization_level"],
        "bits_per_weight": round(tag["size"] * 8 / parameter_count, 3) if parameter_count else None,
        "resident_gb": round(loaded["size_vram"] / BYTES_PER_GB, 3) if loaded else None,
        "disk_gb": round(tag["size"] / BYTES_PER_GB, 3),
        "payload": {"mtp_heads": None, "vision": "vision" in show.get("capabilities", []), "side_tables": None},
    }


def generation_metrics(generation: Generation) -> Json:
    final = generation.final
    metrics = {
        "load_s": distribution(final["load_duration"] / NANOSECONDS, "s"),
        "total_s": distribution(final["total_duration"] / NANOSECONDS, "s"),
        "prompt_tokens_cached": distribution(final.get("prompt_eval_cached_count", 0), "tokens"),
    }
    if generation.ttft_s is not None:
        metrics["ttft_s"] = distribution(round(generation.ttft_s, 6), "s")
    evaluated = final.get("prompt_eval_count", 0) - final.get("prompt_eval_cached_count", 0)
    metrics["prompt_tokens_evaluated"] = distribution(evaluated, "tokens")
    if final.get("prompt_eval_duration") and evaluated > 0:
        rate = evaluated / (final["prompt_eval_duration"] / NANOSECONDS)
        metrics["prefill_tokens_per_s"] = distribution(round(rate, 3), "tokens/s")
    if final.get("eval_duration"):
        rate = final["eval_count"] / (final["eval_duration"] / NANOSECONDS)
        metrics["decode_tokens_per_s"] = distribution(round(rate, 3), "tokens/s")
    return metrics


def hardware_section(swap_delta_mb: float, loaded: Json | None) -> Json:
    readings = {"swap_used_delta_mb": {"unit": "MB", "value": swap_delta_mb, "source": "sysctl vm.swapusage"}}
    readings["model_resident_mb"] = {
        "unit": "MB",
        "value": round(loaded["size_vram"] / BYTES_PER_MB, 1) if loaded else None,
        "source": "ollama /api/ps size_vram",
    }
    return readings


# why: explicit positional inputs avoid coupling the record builder to runner state.
def build_record(  # noqa: PLR0913
    cell: Cell,
    context: Context,
    model: Json,
    generation: Generation | None,
    failure: str | None,
    swap_delta_mb: float,
    loaded: Json | None,
    artefacts: list[Json],
) -> Json:
    record = {
        "schema_version": SCHEMA_VERSION,
        "created_at": context.created_at,
        "host": context.host,
        "engine": {
            "name": "ollama",
            "version": context.engine_version,
            "revision": None,
            "launch_line": context.launch_line,
            "configuration": "defaults",
        },
        "model": model,
        "cache": {
            "layer": "ollama-native",
            "kind": "engine_native",
            "capability": "declared",
            "lossy": False,
            "settings": {},
        },
        "draft": {"source": "none", "artefact_repo": None, "artefact_revision": None, "depth": None},
        "workload": {
            "suite": "raw",
            "scenario": cell.scenario,
            "corpus_slice": cell.corpus_slice,
            "concurrency": 1,
            "input_tokens": None,
            "output_tokens": cell.output_tokens,
            "sampling": {"temperature": 0, "top_p": 1, "seed": cell.seed, "ignore_eos": "not_requested"},
        },
        "driver": context.driver,
        "state": {"cache_state": cell.cache_state, "round": cell.round, "repetition": cell.round},
        "outcome": {"status": "failed" if failure else "ok", "reason": failure},
        "tokens": {
            "prompt_counted": generation.final.get("prompt_eval_count") if generation else None,
            "output_produced": generation.final.get("eval_count") if generation else None,
            "output_sha256": sha256_text(generation.text) if generation else None,
        },
        "metrics": generation_metrics(generation) if generation else {},
        "hardware": hardware_section(swap_delta_mb, loaded),
        "quality": None,
        "artefacts": artefacts,
    }
    return with_record_id(record)
