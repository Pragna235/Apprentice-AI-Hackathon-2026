---
name: adk-google3-setup
description: >-
  Sets up the ADK Python development environment inside a Google3 CitC or Fig
  workspace, Google's internal monorepo checkout, where dependencies resolve
  against an internal artifact registry instead of PyPI. Covers Airlock
  package auth, the uv_setup.sh bootstrap script, the .venv symlink, and
  verifying the result with pytest. Use when starting ADK work in an internal
  client, when .venv is missing or stale, when uv fails with 401 Unauthorized,
  or when the pre-commit linters report they are not installed. Don't use for
  a plain git clone of the public adk-python repository (use adk-setup), for
  running the formatters themselves (use adk-precommit), or for building ADK
  Python with blaze, which the team does not use for unit tests.
---

# ADK Setup in a Google3 Workspace (adk-google3-setup)

Set up `open_source_workspace` inside a CitC or Fig client so `pytest` and the
open-source linters run against the internal artifact registry rather than
PyPI.

## Prerequisites

1. **Python 3.11.** `uv_setup.sh` accepts 3.10, 3.11, 3.12, 3.13 or 3.14 and
   defaults to 3.11.

   ```bash
   python3 --version
   ```

2. **uv.**

   ```bash
   uv --version
   ```

   Install it if missing:

   ```bash
   curl -LsSf https://astral.sh/uv/install.sh | sh
   ```

3. **gcloud login.** `uv_setup.sh` authenticates to the internal registry with
   a gcloud access token and aborts with `Google Cloud credentials are invalid
   or expired` when there is none. Fix that with `gcloud auth login`.

## Setup

1. **Configure Airlock package auth (one-time per machine):**

   ```bash
   gpkg setup
   ```

   `gpkg` is the corp wrapper that sets up Airlock authentication for npm,
   pip, go, and maven package downloads (go/corp-airlock).

2. **Move to the open-source workspace directory** — `uv_setup.sh` refuses to
   run outside a path under `third_party/py/google/adk`, and it creates the
   `.venv` symlink in the current directory:

   ```bash
   cd third_party/py/google/adk/open_source_workspace
   ```

3. **Run the bootstrap script:**

   ```bash
   ./uv_setup.sh 3.11
   ```

   It deactivates any active venv, creates a fresh venv under
   `${HOME}/af_venvs/`, symlinks `.venv` to it, checks gcloud credentials, and
   runs `uv sync --all-extras` against the internal index with a raised HTTP
   timeout and up to four retries (the staging registry connect-times-out on a
   cold cache).

   Skip this step when `.venv` already exists and the user did not ask for a
   rebuild — the script deletes the existing venv and starts over.

4. **Revert the lockfile.** `uv sync` usually rewrites `uv.lock`; lockfile
   churn does not belong in a routine CL:

   ```bash
   # Fig workspace:
   hg revert open_source_workspace/uv.lock
   # Piper client:
   g4 revert third_party/py/google/adk/open_source_workspace/uv.lock
   ```

5. **Verify:**

   ```bash
   .venv/bin/pytest tests/unittests
   ```

## Running commands afterwards

Set `Cwd` to `{workspace_root}/third_party/py/google/adk/open_source_workspace`
and invoke binaries through `.venv/bin/`.

Use `.venv/bin/pytest`, not `uv run pytest` — inside internal containers `uv
run` re-resolves dependencies against the public index and fails with 401
Unauthorized. Do not reach for `blaze build` or `blaze test` either; ADK Python
unit tests are not wired up as blaze targets.

| Task                       | Command                                                    |
| :------------------------- | :--------------------------------------------------------- |
| Run unit tests             | `.venv/bin/pytest tests/unittests`                         |
| Run unit tests in parallel | `.venv/bin/pytest tests/unittests -n auto`                 |
| Run one test file          | `.venv/bin/pytest tests/unittests/agents/test_base_agent.py` |
| Format and lint            | `scripts/run_precommit.sh` (see the `adk-precommit` skill) |
| Launch the web UI          | `.venv/bin/adk web {agents_dir}`                           |
| Run an agent from the CLI  | `.venv/bin/adk run {agent_dir}`                            |
