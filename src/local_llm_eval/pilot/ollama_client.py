import hashlib
import json
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any, Protocol

Json = dict[str, Any]


class OllamaError(RuntimeError):
    pass


@dataclass(frozen=True)
class Generation:
    final: Json
    text: str
    ttft_s: float | None


class OllamaPort(Protocol):
    def version(self) -> str: ...

    def show(self, model: str) -> Json: ...

    def tags(self) -> list[Json]: ...

    def running(self) -> list[Json]: ...

    def unload(self, model: str, settle_s: float = 30) -> None: ...

    def pull(self, model: str) -> None: ...

    def delete(self, model: str) -> None: ...

    def generate(self, model: str, prompt: str, options: Json) -> Generation: ...


@dataclass(frozen=True)
class OllamaClient:
    base_url: str = "http://localhost:11434"
    timeout_s: float = 900

    def request(self, path: str, body: Json | None = None) -> urllib.request.Request:
        data = None if body is None else json.dumps(body).encode("utf-8")
        return urllib.request.Request(self.base_url + path, data=data, headers={"Content-Type": "application/json"})

    def call(self, path: str, body: Json | None = None) -> Json:
        try:
            with urllib.request.urlopen(self.request(path, body), timeout=self.timeout_s) as response:
                return json.loads(response.read() or b"{}")
        except urllib.error.HTTPError as error:
            raise OllamaError(error_message(error)) from error

    def version(self) -> str:
        return self.call("/api/version")["version"]

    def show(self, model: str) -> Json:
        return self.call("/api/show", {"model": model})

    def tags(self) -> list[Json]:
        return self.call("/api/tags")["models"]

    def running(self) -> list[Json]:
        return self.call("/api/ps")["models"]

    def unload(self, model: str, settle_s: float = 30) -> None:
        self.call("/api/generate", {"model": model, "keep_alive": 0})
        deadline = time.monotonic() + settle_s
        while any(entry["name"] == model for entry in self.running()):
            if time.monotonic() > deadline:
                raise OllamaError(f"{model} still loaded {settle_s}s after keep_alive 0")
            time.sleep(0.5)

    def pull(self, model: str) -> None:
        body = {"model": model, "stream": True}
        try:
            with urllib.request.urlopen(self.request("/api/pull", body), timeout=self.timeout_s) as response:
                for line in response:
                    chunk = json.loads(line)
                    if "error" in chunk:
                        raise OllamaError(chunk["error"])
        except urllib.error.HTTPError as error:
            raise OllamaError(error_message(error)) from error

    def delete(self, model: str) -> None:
        request = urllib.request.Request(
            self.base_url + "/api/delete",
            data=json.dumps({"model": model}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="DELETE",
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout_s) as response:
                response.read()
        except urllib.error.HTTPError as error:
            raise OllamaError(error_message(error)) from error

    def generate(self, model: str, prompt: str, options: Json) -> Generation:
        body = {"model": model, "prompt": prompt, "stream": True, "think": False, "options": options}
        started = time.monotonic()
        first_token_s = None
        pieces = []
        final: Json = {}
        try:
            with urllib.request.urlopen(self.request("/api/generate", body), timeout=self.timeout_s) as response:
                for line in response:
                    chunk = json.loads(line)
                    if "error" in chunk:
                        raise OllamaError(chunk["error"])
                    if chunk.get("response") and first_token_s is None:
                        first_token_s = time.monotonic() - started
                    pieces.append(chunk.get("response", ""))
                    final = chunk
        except urllib.error.HTTPError as error:
            raise OllamaError(error_message(error)) from error
        return Generation(
            final={key: value for key, value in final.items() if key != "context"},
            text="".join(pieces),
            ttft_s=first_token_s,
        )


def error_message(error: urllib.error.HTTPError) -> str:
    body = error.read().decode("utf-8", errors="replace")
    try:
        return f"HTTP {error.code}: {json.loads(body)['error']}"
    except (ValueError, KeyError):
        return f"HTTP {error.code}: {body.strip() or error.reason}"


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()
