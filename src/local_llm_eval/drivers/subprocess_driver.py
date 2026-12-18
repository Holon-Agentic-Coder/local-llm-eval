import subprocess
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class DriverSpec:
    name: str
    python_version: str
    package_pin: str
    executable: str

    def command(self, args: Sequence[str]) -> list[str]:
        return ["uv", "run", "--python", self.python_version, "--with", self.package_pin, self.executable, *args]


def run_driver(
    spec: DriverSpec,
    args: Sequence[str],
    cwd: Path | None = None,
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(spec.command(args), cwd=cwd, capture_output=True, text=True, check=False)
