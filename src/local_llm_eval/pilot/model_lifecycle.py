import json
import shutil
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from local_llm_eval.pilot.ollama_client import OllamaClient, OllamaError

Json = dict[str, Any]

REGISTRY = "https://registry.ollama.ai/v2"
MANIFEST_ACCEPT = (
    "application/vnd.docker.distribution.manifest.v2+json, "
    "application/vnd.ollama.image.manifest, application/vnd.ollama.image.model"
)
DISK_MARGIN_BYTES = 10 * 10**9


@dataclass(frozen=True)
class Lease:
    model: str
    pre_existing: bool
    digest: str | None
    size_bytes: int | None


def utc_now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def free_disk_bytes(path: Path) -> int:
    return shutil.disk_usage(path).free


def registry_fetch(url: str) -> Json:
    request = urllib.request.Request(url, headers={"Accept": MANIFEST_ACCEPT})
    with urllib.request.urlopen(request, timeout=60) as response:
        return json.loads(response.read())


def registry_model_bytes(name: str, fetch: Callable[[str], Json] = registry_fetch) -> int:
    repository = name if "/" in name else f"library/{name}"
    model, separator, tag = repository.rpartition(":")
    if not separator:
        model, tag = model, "latest"
    manifest = fetch(f"{REGISTRY}/{model}/manifests/{tag}")
    return sum(layer["size"] for layer in manifest["layers"])


def lifecycle_log(path: Path) -> Callable[..., None]:
    def log(event: str, **fields: Any) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        row = {"created_at": utc_now(), "event": event, **fields}
        with path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(row, sort_keys=True) + "\n")

    return log


def acquire(
    client: OllamaClient,
    model: str,
    log: Callable[..., None],
    free_bytes: Callable[[], int],
    fetch: Callable[[str], Json] = registry_fetch,
) -> Lease:
    existing = next((entry for entry in client.tags() if entry["name"] == model), None)
    if existing is not None:
        log("kept", model=model, reason="already present; the run removes only what it created")
        return Lease(model, True, existing["digest"], existing["size"])
    try:
        size = registry_model_bytes(model, fetch)
    except OllamaError as error:
        raise SystemExit(
            f"{model}: registry size probe failed ({error}); refusing to download an unverified size"
        ) from error
    free = free_bytes()
    if free < size + DISK_MARGIN_BYTES:
        raise SystemExit(
            f"{model}: refusing to download {size / 1e9:.1f} GB; "
            f"{free / 1e9:.1f} GB free, the ruling keeps a {DISK_MARGIN_BYTES / 1e9:.0f} GB margin"
        )
    log("download_started", model=model, size_bytes=size)
    client.pull(model)
    digest = next((entry for entry in client.tags() if entry["name"] == model), {}).get("digest")
    log("download_finished", model=model, size_bytes=size, digest=digest)
    return Lease(model, False, digest, size)


def release(client: OllamaClient, lease: Lease, log: Callable[..., None], free_bytes: Callable[[], int]) -> None:
    if lease.pre_existing:
        return
    free = free_bytes()
    if lease.size_bytes is not None and free >= lease.size_bytes + DISK_MARGIN_BYTES:
        log(
            "retained",
            model=lease.model,
            size_bytes=lease.size_bytes,
            free_bytes=free,
            reason="disk still covers another pack plus the margin",
        )
        return
    try:
        client.delete(lease.model)
        log("cleanup_finished", model=lease.model, free_bytes=free)
    except OllamaError as error:
        log("cleanup_failed", model=lease.model, error=str(error))
