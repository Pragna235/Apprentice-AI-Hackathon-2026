# Verifying an adk_bot change locally

Three checks, cheapest first. Run them from the package root unless a snippet
says otherwise:

```bash
cd {workspace_root}/google3/third_party/py/google/adk/_agents/adk_bot
```

## 1. Unit tests

Run these after touching any intake or worker module.

```bash
PYTHONPATH=. python3 -m unittest discover -s tests -t . -p "*_test.py"
```

The local run reuses fixed `/tmp` fixture directories, so a leftover from an
earlier run can fail `diff_import_worker_test`; `rm -rf /tmp/adkbot_test_*` and
re-run. Presubmit and TAP run the sandboxed equivalent,
`//third_party/py/google/adk/_agents/adk_bot:adk_bot_test`.

## 2. Dry-run a role

Catches a `NameError`, an unhandled exception, or a flag mismatch in seconds.
`--dry_run` swaps in an inert workspace (no CitC client, no CL, no mail), skips
the CNS state snapshot, and puts `sheets_utils` in read-only mode; `--once`
runs a single poll and exits.

The package is pure standard library, so no virtualenv is involved:

```bash
PYTHONPATH=. python3 -m adk_bot.main \
  --role=issue_triage \
  --repo=google/adk-python \
  --bot_user=groupagent-adk-bot \
  --state_db=/tmp/adkbot_dryrun/state.sqlite \
  --work_dir=/tmp/adkbot_dryrun \
  --once \
  --dry_run
```

Point `--state_db` and `--work_dir` at a scratch path: their defaults sit under
`/var/adkbot`, which is the capsule's layout, not yours. `--prompts_dir`
already defaults to the package's own `prompts/`, so leave it alone. `--help`
lists every role.

`python3 -m adk_bot.main_bin` does not work outside the built `.par` — that
wrapper imports the package by its absolute google3 path so the self-contained
binary can resolve it.

## 3. Exercise the offline sync gate

Only when a dry run is not enough: this runs the real `uv sync` the capsule's
test gate runs, and to get a tree to sync it calls `g4 citc`, creating and
then deleting an actual CitC client **under your own LDAP**.

Pass your own user, not the robot's. The `user=` argument only chooses which
`/google/src/cloud/{user}` tree is inspected; the client itself is always
created as whoever runs the code, so passing the robot's name makes the lookup
miss and the call fail with `citc client created but adk path missing`.

```python
import getpass
import os
import sys

pkg = "{workspace_root}/google3/third_party/py/google/adk/_agents/adk_bot"
sys.path.insert(0, pkg)

from adk_bot import _ci
from adk_bot import agent_env
from adk_bot.workspace import CitcWorkspace

agent_env.ensure_staged_uv(os.path.join(pkg, "bin/uv"))
agent_env.ensure_staged_uv_cache(os.path.join(pkg, "uv-cache.tar.gz"))

ws = CitcWorkspace(user=getpass.getuser())
client_path = ws.create("test-sim")
try:
  synced, detail = _ci.sync(_ci.client_g3(client_path))
  print(synced, detail)
finally:
  ws.delete("test-sim")
```

`bin/uv` and `uv-cache.tar.gz` are not checked into google3, so this only works
in a workspace where they have been staged. Without them `_ci.sync` reports the
same dependency-cache miss the capsule reports.
