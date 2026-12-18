import errno
import os
import socket
import subprocess
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

CREDENTIAL_ENV_VARS = (
    "GITHUB_TOKEN",
    "GH_TOKEN",
    "BOARD_TOKEN",
    "REPO_CONFIG_TOKEN",
    "GH_ENTERPRISE_TOKEN",
    "GITHUB_ENTERPRISE_TOKEN",
    "OPENAI_API_KEY",
    "ANTHROPIC_API_KEY",
    "HF_TOKEN",
    "HUGGING_FACE_HUB_TOKEN",
)
LOOPBACK_HOSTS = frozenset({"127.0.0.1", "::1", "localhost"})
GH_WRITE_METHODS = frozenset({"POST", "PATCH", "PUT", "DELETE"})
GH_WRITE_VERBS = frozenset(
    {
        "add",
        "close",
        "comment",
        "create",
        "delete",
        "edit",
        "field-create",
        "item-add",
        "item-delete",
        "item-edit",
        "link",
        "merge",
        "ready",
        "remove",
        "reopen",
        "set",
        "unlink",
    }
)


def _command_tokens(args: object) -> list[str]:
    if isinstance(args, str):
        return args.split()
    if isinstance(args, list | tuple):
        return [str(part) for part in args]
    return []


def _gh_api_is_write(tokens: list[str]) -> bool:
    method = "GET"
    has_payload = False
    for index, token in enumerate(tokens[2:], start=2):
        if token in {"-X", "--method"} and index + 1 < len(tokens):
            method = tokens[index + 1].upper()
        elif token.startswith("--method="):
            method = token.split("=", 1)[1].upper()
        elif token.startswith("-X") and len(token) > 2:
            method = token[2:].upper()
        elif token in {"-f", "-F", "--field", "--raw-field", "--input"}:
            has_payload = True
    if method in GH_WRITE_METHODS:
        return True
    return has_payload and method != "GET"


def is_mutating_command(args: object) -> bool:
    tokens = _command_tokens(args)
    if not tokens:
        return False
    binary = Path(tokens[0]).name
    if binary == "git":
        return len(tokens) > 1 and tokens[1] == "push"
    if binary != "gh" or len(tokens) < 2:
        return False
    if tokens[1] == "api":
        return _gh_api_is_write(tokens)
    return any(token in GH_WRITE_VERBS for token in tokens[1:3])


@pytest.fixture(autouse=True)
def hermetic_test_guard(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    for name in CREDENTIAL_ENV_VARS:
        monkeypatch.delenv(name, raising=False)

    orig_connect = socket.socket.connect
    orig_connect_ex = socket.socket.connect_ex

    def _guard_socket(sock: socket.socket, address: object) -> None:
        if sock.family in {socket.AF_INET, socket.AF_INET6} and isinstance(address, tuple) and address:
            host = str(address[0])
            if host not in LOOPBACK_HOSTS:
                raise PermissionError(errno.EACCES, f"non-loopback network connection refused in tests: {address!r}")

    def guarded_connect(self: socket.socket, address: Any) -> None:
        _guard_socket(self, address)
        orig_connect(self, address)

    def guarded_connect_ex(self: socket.socket, address: Any) -> int:
        _guard_socket(self, address)
        return orig_connect_ex(self, address)

    monkeypatch.setattr(socket.socket, "connect", guarded_connect)
    monkeypatch.setattr(socket.socket, "connect_ex", guarded_connect_ex)

    orig_popen_init = subprocess.Popen.__init__

    def guarded_popen_init(self: subprocess.Popen[Any], args: Any, *pargs: Any, **kwargs: Any) -> None:
        if is_mutating_command(args):
            raise PermissionError(f"mutating subprocess command refused in tests: {args!r}")
        orig_popen_init(self, args, *pargs, **kwargs)

    monkeypatch.setattr(subprocess.Popen, "__init__", guarded_popen_init)
    os.environ.pop("GITHUB_TOKEN", None)
    yield
