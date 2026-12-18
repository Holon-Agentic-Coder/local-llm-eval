import json
import re
from collections import defaultdict
from collections.abc import Iterable, Sequence
from pathlib import Path

from local_llm_eval.result_record import Record, validate_record

SUITE_ORDER = ("raw", "cache", "draft")
RECORD_LINK_RE = re.compile(r"\[([0-9a-f]{8})\]\(#record-([0-9a-f]{8})\)")
RECORD_ANCHOR_RE = re.compile(r"^<a id=\"record-([0-9a-f]{8})\"></a>`([0-9a-f]{64})`$")


def load_records(paths: Iterable[Path]) -> list[Record]:
    records: list[Record] = []
    for path in sorted(paths):
        text = path.read_text(encoding="utf-8").strip()
        if not text:
            continue
        if path.suffix == ".jsonl":
            records.extend(json.loads(line) for line in text.splitlines() if line.strip())
        else:
            loaded = json.loads(text)
            if isinstance(loaded, list):
                records.extend(loaded)
            else:
                records.append(loaded)
    return records


def validate_records(records: Sequence[Record]) -> None:
    for index, record in enumerate(records):
        problems = validate_record(record)
        if problems:
            joined = "; ".join(problems)
            raise ValueError(f"record {index} ({record.get('record_id', 'unknown')}) is invalid: {joined}")


def _record_sort_key(record: Record) -> tuple[object, ...]:
    engine = record["engine"]
    model = record["model"]
    cache_choice = record["cache"]
    draft = record["draft"]
    workload = record["workload"]
    state = record["state"]
    return (
        engine["name"],
        engine["configuration"],
        model["pack_repo"],
        model["pack_revision"],
        cache_choice["layer"],
        draft["source"],
        workload["scenario"],
        workload["corpus_slice"],
        state["cache_state"],
        state["round"],
        state["repetition"],
        record["record_id"],
    )


def _format_metric(metrics: dict[str, dict[str, float | int | str]], name: str, decimals: int) -> str:
    if name not in metrics:
        return "—"
    dist = metrics[name]
    p50 = float(dist["p50"])
    base = f"{p50:.{decimals}f}"
    if int(dist["n"]) > 1:
        stddev = float(dist["stddev"])
        return f"{base} (±{stddev:.{decimals}f})"
    return base


def _format_model(model: dict[str, object]) -> str:
    pack = str(model["pack_repo"]).removeprefix("registry.ollama.ai/library/")
    fmt = model["format"]
    quant = model["quant_scheme"]
    bpw = model["bits_per_weight"]
    bpw_text = f"{bpw:.2f} bpw" if isinstance(bpw, int | float) else "bpw n/a"
    return f"{pack} ({fmt}/{quant}, {bpw_text})"


def _format_cache(cache_choice: dict[str, object]) -> str:
    parts = [str(cache_choice["layer"]), str(cache_choice["kind"]), str(cache_choice["capability"])]
    if cache_choice["lossy"]:
        parts.append("lossy")
    return f"{parts[0]} ({', '.join(parts[1:])})"


def _format_caveats(record: Record) -> str:
    outcome = record["outcome"]
    if outcome["status"] != "ok":
        return f"{outcome['status']}: {outcome['reason']}"
    caveats: list[str] = []
    cache_choice = record["cache"]
    if cache_choice["capability"] != "probed":
        caveats.append(f"cache: {cache_choice['capability']}")
    if cache_choice["lossy"]:
        caveats.append("lossy")
    metrics = record["metrics"]
    if any(int(dist["n"]) == 1 for dist in metrics.values()):
        caveats.append("n=1")
    sampling = record["workload"]["sampling"]
    if sampling["ignore_eos"] == "not_honoured":
        caveats.append("ignore_eos: not_honoured")
    quality = record["quality"]
    if quality is not None:
        gate = "pass" if quality["passed"] else "fail"
        caveats.append(f"quality: {gate} (delta={quality['delta']:.3g})")
    return "; ".join(caveats) if caveats else "—"


def _escape_cell(value: str) -> str:
    return value.replace("|", "\\|").replace("\n", " ")


def _format_row(record: Record) -> str:
    short_id = record["record_id"][:8]
    engine = record["engine"]
    state = record["state"]
    metrics = record["metrics"]
    is_ok = record["outcome"]["status"] == "ok"
    cells = [
        f"{engine['name']} ({engine['configuration']})",
        _format_model(record["model"]),
        _format_cache(record["cache"]),
        str(record["draft"]["source"]),
        f"{state['cache_state']} r{state['round']}.{state['repetition']}",
        str(record["outcome"]["status"]),
        _format_metric(metrics, "ttft_s", 3) if is_ok else "—",
        _format_metric(metrics, "prefill_tokens_per_s", 1) if is_ok else "—",
        _format_metric(metrics, "decode_tokens_per_s", 1) if is_ok else "—",
        _format_caveats(record),
        f"[{short_id}](#record-{short_id})",
    ]
    escaped = [_escape_cell(cell) for cell in cells]
    return "| " + " | ".join(escaped) + " |"


def _suite_table(records: Sequence[Record]) -> list[str]:
    header = (
        "| Engine | Model | Cache | Draft | State | Status | TTFT (s) | Prefill (tok/s) | Decode (tok/s) "
        "| Caveats / Reason | Record |"
    )
    separator = "| :--- | :--- | :--- | :--- | :--- | :--- | ---: | ---: | ---: | :--- | :--- |"
    lines = [header, separator]
    for record in sorted(records, key=_record_sort_key):
        lines.append(_format_row(record))
    return lines


def _records_index(records: Sequence[Record]) -> list[str]:
    lines = [
        "## Records",
        "",
        "| Anchor | Record ID | Created | Envelope | Engine | Model | Status |",
        "| :--- | :--- | :--- | :--- | :--- | :--- | :--- |",
    ]
    for record in sorted(records, key=lambda r: (r["host"]["envelope_id"], *_record_sort_key(r))):
        rid = record["record_id"]
        short_id = rid[:8]
        pack = str(record["model"]["pack_repo"]).removeprefix("registry.ollama.ai/library/")
        lines.append(
            f'| <a id="record-{short_id}"></a>`{rid}` | `{short_id}` | {record["created_at"]} '
            f"| {record['host']['envelope_id']} | {record['engine']['name']} | {pack} "
            f"| {record['outcome']['status']} |"
        )
    return lines


def render_scorecard(records: Sequence[Record], title: str = "Benchmark scorecard") -> str:
    validate_records(records)
    if not records:
        return f"# {title}\n\nNo result records supplied.\n"

    by_suite: dict[str, dict[str, list[Record]]] = defaultdict(lambda: defaultdict(list))
    for record in records:
        by_suite[record["workload"]["suite"]][record["host"]["envelope_id"]].append(record)

    lines = [
        f"# {title}",
        "",
        "Generated strictly from validated result records. Suites are separated and host envelopes are never pooled.",
        "",
    ]

    for suite in SUITE_ORDER:
        envelopes = by_suite.get(suite)
        lines.append(f"## Suite: {suite}")
        lines.append("")
        if not envelopes:
            lines.append("_No records for this suite._")
            lines.append("")
            continue
        for envelope_id in sorted(envelopes):
            lines.append(f"### Host envelope: `{envelope_id}`")
            lines.append("")
            lines.extend(_suite_table(envelopes[envelope_id]))
            lines.append("")

    lines.extend(_records_index(records))
    lines.append("")
    return "\n".join(lines)


def _parse_numeric_cell(cell: str) -> float | None:
    stripped = cell.strip()
    if stripped == "—":
        return None
    first = stripped.split(" ", 1)[0]
    try:
        return float(first)
    except ValueError:
        return None


METRIC_COLUMNS = (
    (6, "ttft_s", 3),
    (7, "prefill_tokens_per_s", 1),
    (8, "decode_tokens_per_s", 1),
)


def _verify_row_metrics(columns: list[str], short_id: str, record: Record) -> list[str]:
    problems: list[str] = []
    for col_idx, metric_name, decimals in METRIC_COLUMNS:
        rendered = _parse_numeric_cell(columns[col_idx])
        if rendered is None:
            continue
        metric = record["metrics"].get(metric_name)
        if metric is None:
            problems.append(f"record {short_id} has no {metric_name} for rendered value {rendered}")
            continue
        expected = round(float(metric["p50"]), decimals)
        if round(rendered, decimals) != expected:
            problems.append(
                f"record {short_id} {metric_name}: rendered {rendered} does not match record p50 {expected}"
            )
    return problems


def _verify_table_line(
    line: str, by_short_id: dict[str, Record], defined_anchors: set[str], problems: list[str]
) -> None:
    columns = [col.strip() for col in line.strip().strip("|").split("|")]
    if not columns or columns[0] in {"Engine", "Anchor"} or set(columns[0]) <= {":", "-", " "}:
        return
    anchor_match = RECORD_ANCHOR_RE.match(columns[0])
    if anchor_match:
        short_id, full_id = anchor_match.groups()
        record = by_short_id.get(short_id)
        if record is None or record["record_id"] != full_id:
            problems.append(f"unknown record anchor {full_id}")
        else:
            defined_anchors.add(short_id)
        return
    if len(columns) != 11:
        return
    link_match = RECORD_LINK_RE.search(columns[10])
    if not link_match:
        problems.append(f"row missing record link: {line}")
        return
    short_id = link_match.group(1)
    record = by_short_id.get(short_id)
    if record is None:
        problems.append(f"row references unknown record {short_id}")
        return
    problems.extend(_verify_row_metrics(columns, short_id, record))


def verify_scorecard_traceability(markdown: str, records: Sequence[Record]) -> list[str]:
    by_short_id = {record["record_id"][:8]: record for record in records}
    defined_anchors: set[str] = set()
    problems: list[str] = []

    for line in markdown.splitlines():
        if line.startswith("|"):
            _verify_table_line(line, by_short_id, defined_anchors, problems)

    for link_match in RECORD_LINK_RE.finditer(markdown):
        short_id = link_match.group(1)
        if short_id not in defined_anchors:
            problems.append(f"record link {short_id} has no anchor in Records table")

    return problems
