---
name: adk-precommit
description: >-
  Runs the ADK Python open-source repo's formatters and linters (ruff, isort,
  pyink, addlicense, codespell, mdformat, plus the repo's own license and
  compliance checks) from inside a Google3 checkout, where the pre-commit
  framework itself cannot run because there is no git directory. Use when
  formatting or lint-checking anything under open_source_workspace, before
  creating or uploading an ADK CL, when CI reports a formatting or lint
  failure, or when run_precommit.sh prints "SKIPPED: not installed" for every
  hook. Don't use for Google3-wide formatting (use g4 fix or hg fix), for
  running unit tests (use pytest under open_source_workspace), or for
  debugging the adk_bot agent (use adk-bot-debug).
---

# ADK Open Source Workspace Pre-commit

Format and lint `third_party/py/google/adk/open_source_workspace` the way CI
does. Running this before every ADK CL is team policy
([AGENTS.md](google3/third_party/py/google/adk/_agents/AGENTS.md)).

`g4 fix` / `hg fix` apply Google3 formatters, not this repo's open-source ones,
so they produce a diff CI still rejects. The `pre-commit` framework itself is
also unusable here: it requires a `.git` directory, which a Piper or Fig
checkout does not have. `scripts/run_precommit.sh` parses
`.pre-commit-config.yaml` and invokes each hook's tool directly instead.

## Prerequisite: a synced .venv

Every hook resolves its tool with `shutil.which`. Without a venv on PATH each
one prints `SKIPPED: '{tool}' not installed` and the run still ends with
`All checks passed.` — a green summary that formatted nothing. Check the
interpreter, not the directory, because `.venv` is a symlink into
`~/af_venvs/` that can outlive its target:

```bash
# Cwd: third_party/py/google/adk/open_source_workspace
test -x .venv/bin/python || ./uv_setup.sh 3.11
```

Run `./uv_setup.sh` only when that test fails. It deletes and recreates the
venv from scratch (`uv sync --all-extras` against an internal Artifact
Registry, so `gcloud auth login` must be current), which costs minutes and
churns `uv.lock`.

Revert that churn before uploading — lockfile noise in an unrelated CL is what
this catches:

```bash
hg revert open_source_workspace/uv.lock
# or, in a Piper client:
g4 revert third_party/py/google/adk/open_source_workspace/uv.lock
```

## Commands

`run_precommit.sh` picks the first interpreter that already has the dev tools:
the repo `.venv`, then `$VIRTUAL_ENV`, then `uv run --extra dev`, then bare
`python3`. Inside Google3 the `uv run` fallback fails with 401 against the
staging registry, which is the other way a run silently degrades to skips.

Path arguments resolve against the repo root, not the current directory, so
the script works from anywhere; the examples use the repo root for clarity.

```bash
# Cwd: third_party/py/google/adk/open_source_workspace

# Auto-fix everything (default).
scripts/run_precommit.sh

# Verify only, exit non-zero if changes are needed. This is the CI check.
scripts/run_precommit.sh --check

# Scope to paths for a faster loop.
scripts/run_precommit.sh src tests
```

With no path arguments the default set is `src`, `tests`, `contributing`,
`pyproject.toml`, the top-level markdown files, `tox.ini`,
`.pre-commit-config.yaml`, and the repo's shell scripts.

## What actually runs

In config order, each printed under a `=== {hook_id} ===` header:

Hook                  | Fixes in place | Scope
--------------------- | -------------- | ----------------------------------
`check-yaml`          | no             | `*.yaml`, `*.yml`
`end-of-file-fixer`   | yes            | text files
`trailing-whitespace` | yes            | text files
`pyproject-fmt`       | yes            | `pyproject.toml`
`ruff`                | yes            | `src/` only
`isort`               | yes            | `*.py`
`pyink`               | yes            | `*.py`
`addlicense`          | yes            | `*.py`, `*.sh`
`check-new-py-prefix` | no             | new files under `src/google/adk/`
`compliance-checks`   | no             | `*.py` outside `scripts/`
`update-constraints`  | yes            | `pyproject.toml`, `constraints-*.txt`
`mdformat`            | yes            | `README.md`, `CONTRIBUTING.md`, `contributing/*.md`
`codespell`           | yes            | text files

Everything under `src/google/adk/cli/browser/`, `src/google/adk/v1/`, and
`v1_tests/` is excluded globally.

Two hooks skip for reasons unrelated to your code, and say so:

-   `addlicense` is a Go binary, not a Python dev extra, so a synced venv does
    not supply it: `go install github.com/google/addlicense@latest`.
-   `update-constraints` needs `pypi.org` and prints
    `SKIPPED: offline (cannot reach pypi.org)` when it is unreachable.

Treat any `SKIPPED:` line as a hook that did not run. Re-read the output for
them before believing `All checks passed.`
