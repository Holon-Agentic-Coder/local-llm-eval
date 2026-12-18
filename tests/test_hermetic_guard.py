import os
import socket
import subprocess

import pytest


def test_credential_tokens_are_stripped():
    for name in ("GITHUB_TOKEN", "GH_TOKEN", "BOARD_TOKEN", "REPO_CONFIG_TOKEN"):
        assert name not in os.environ


def test_non_loopback_socket_is_refused():
    with (
        socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock,
        pytest.raises(PermissionError, match="non-loopback"),
    ):
        sock.connect(("93.184.216.34", 443))


def test_loopback_socket_is_allowed_by_guard():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as server:
        server.bind(("127.0.0.1", 0))
        server.listen(1)
        port = server.getsockname()[1]
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as client:
            client.connect(("127.0.0.1", port))


def test_gh_api_post_and_git_push_are_refused():
    with pytest.raises(PermissionError, match="mutating subprocess"):
        subprocess.run(["gh", "api", "-X", "POST", "repos/o/r/issues"], check=False)
    with pytest.raises(PermissionError, match="mutating subprocess"):
        subprocess.run(["git", "push", "origin", "main"], check=False)
