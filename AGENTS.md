# Agent Entry Point

Read [`.agents/workflows.md`](.agents/workflows.md) for board columns, decision-record format, and file naming rules
before making changes. Work is tracked in GitHub Issues and
[Project #1](https://github.com/orgs/Holon-Agentic-Coder/projects/1).

## Rules

- **Tests:** Run unit tests only as `uv run pytest` from the repository root (`tests/`, `board/tests/`,
  `terraform/tests/`). Tests that need a real inference server or Apple Silicon hardware carry the `integration_test`
  marker ([conventions decision 0002](docs/decisions/conventions/0002_tests_on_macos_only.md)). Every test runs under
  the hermetic guard in [`tests/conftest.py`](tests/conftest.py) (tokens stripped, non-loopback sockets and mutating
  `gh`/`git push` refused).
- **Hygiene & type checks:** Run `uv run ruff check .`, `uv run ruff format --check .`, `uv run ty check`,
  `uv run pyright`, `npx --yes prettier@3.10.1 --check "**/*.{md,yml,yaml,json}"`, and
  `uv run python scripts/check_self_explaining_code.py`.
- **Self-explaining code:** No docstrings and no explanatory comments; only `# why:` comments and machine directives
  (`noqa`, `type:`, `pragma:`, `fmt:`, `shellcheck`, `ruff:`, `pyright:`) are allowed, enforced by
  [`scripts/check_self_explaining_code.py`](scripts/check_self_explaining_code.py)
  ([conventions decision 0006](docs/decisions/conventions/0006_self_explaining_code.md)).
- **Git & commits:** Never run `git add -A`, `git add .`, `git stash`, or `--no-verify`. Never commit attribution
  trailers (`Co-authored-by`, `Co-developed-by`, `Generated-by`, `Assisted-by`, or `🤖 Generated with ...`), enforced by
  [`scripts/check_commit_trailers.py`](scripts/check_commit_trailers.py). Enable the local `pre-commit` (credentials and
  scratch files, [`scripts/pre_commit_check.py`](scripts/pre_commit_check.py)) and `commit-msg` hooks with
  `git config core.hooksPath .githooks`.
- **Decision records:** Follow [`.agents/workflows.md`](.agents/workflows.md). Dates in decision records must come from
  `date -u +%Y-%m-%d` at write time, never typed from memory.
- **File naming:** Follow [`.agents/workflows.md`](.agents/workflows.md) and
  [conventions decision 0001](docs/decisions/conventions/0001_file_naming.md) (kebab-case for `.github/workflows/`,
  snake_case for everything else).
