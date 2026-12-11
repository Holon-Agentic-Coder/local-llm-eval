import hashlib
import json
from collections.abc import Callable, Iterator
from functools import cache
from importlib.resources import files
from typing import Any

from jsonschema import Draft202012Validator
from jsonschema.protocols import Validator

Record = dict[str, Any]

SCHEMA_FILES = {1: "result_record_v1.json", 2: "result_record_v2.json"}
DRAFT_SOURCES_WITH_ARTEFACT = frozenset({"draft_model", "eagle3", "dflash", "dflash2", "dspark", "assistant"})


@cache
def load_schema(version: int) -> dict[str, Any]:
    schema_text = files("local_llm_eval.schemas").joinpath(SCHEMA_FILES[version]).read_text(encoding="utf-8")
    return json.loads(schema_text)


@cache
def schema_validator(version: int) -> Validator:
    return Draft202012Validator(load_schema(version))


def compute_record_id(record: Record) -> str:
    content = {key: value for key, value in record.items() if key != "record_id"}
    canonical = json.dumps(content, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def with_record_id(record: Record) -> Record:
    return {**record, "record_id": compute_record_id(record)}


def schema_problems(record: Record, version: int) -> Iterator[str]:
    for error in sorted(schema_validator(version).iter_errors(record), key=lambda error: list(error.absolute_path)):
        location = "/".join(str(part) for part in error.absolute_path) or "<record>"
        yield f"{location}: {error.message}"


def outcome_problems(record: Record) -> Iterator[str]:
    status, reason = record["outcome"]["status"], record["outcome"]["reason"]
    if status == "ok" and reason is not None:
        yield "outcome/reason: must be null when status is ok"
    if status != "ok" and reason is None:
        yield f"outcome/reason: required when status is {status}"
    if status == "ok" and not record["metrics"]:
        yield "metrics: an ok record carries at least one metric"


def cache_problems(record: Record) -> Iterator[str]:
    cache_choice = record["cache"]
    if cache_choice["kind"] == "none" and cache_choice["lossy"]:
        yield "cache/lossy: a record with no cache cannot be lossy"
    if cache_choice["lossy"] and record["outcome"]["status"] == "ok" and record["quality"] is None:
        yield "quality: required when the cache is lossy and the outcome is ok"


def draft_problems(record: Record) -> Iterator[str]:
    draft = record["draft"]
    pinned = (draft["artefact_repo"], draft["artefact_revision"])
    if draft["source"] == "none" and (any(value is not None for value in pinned) or draft["depth"] is not None):
        yield "draft: artefact and depth must be null when the source is none"
    if draft["source"] in DRAFT_SOURCES_WITH_ARTEFACT and None in pinned:
        yield f"draft: source {draft['source']} needs artefact_repo and artefact_revision"


def distribution_problems(record: Record) -> Iterator[str]:
    for name, distribution in record["metrics"].items():
        if not distribution["p50"] <= distribution["p95"] <= distribution["p99"]:
            yield f"metrics/{name}: percentiles must satisfy p50 <= p95 <= p99"


def identity_problems(record: Record) -> Iterator[str]:
    if record["record_id"] != compute_record_id(record):
        yield "record_id: does not match the sha256 of the record content"


SEMANTIC_RULES: tuple[Callable[[Record], Iterator[str]], ...] = (
    outcome_problems,
    cache_problems,
    draft_problems,
    distribution_problems,
    identity_problems,
)


def validate_record(record: Record) -> list[str]:
    version = record.get("schema_version")
    if version not in SCHEMA_FILES:
        return [f"schema_version: unsupported value {version!r}; known versions are {sorted(SCHEMA_FILES)}"]
    problems = list(schema_problems(record, version))
    if problems:
        return problems
    return [problem for rule in SEMANTIC_RULES for problem in rule(record)]
