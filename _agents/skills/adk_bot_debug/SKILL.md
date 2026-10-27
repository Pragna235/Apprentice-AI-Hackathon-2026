---
name: adk-bot-debug
description: >-
  Diagnoses the adk-bot maintenance agent when it stops working: which of its
  per-role sidecar processes are alive on the capsule VM, what their logs say,
  whether the staged binaries and offline dependency cache the test gate needs
  are actually present, and why its Google Sheets or CNS state writes fail.
  Use when adk-bot has stopped importing PRs or filing CLs, a role is missing
  from the process list, a sidecar log shows a traceback, gsheets returns
  permission denied, or a change to the adk_bot code needs a local dry run
  before it ships. Don't use for deploying, redeploying or tearing down the
  capsule (the package README.md and g3doc cover that), for formatting ADK
  code (use adk-precommit), or for importing a GitHub PR (use adk-pr-to-cl).
---

# Debugging adk-bot

`adk-bot` runs as one Marina capsule under the `groupagent-adk-bot` identity,
with one always-on sidecar per role. A wedged role does not take the others
down, so "the bot looks up" is never evidence that the role you care about is.

```bash
CPL=/google/bin/releases/remoteshell-cpl/cpl
```

Deploying, tearing down and rebuilding the dep cache are out of scope here —
see the package `README.md` and `g3doc/index.md`.

## 1. Find the capsule and check the roles

Never hard-code an instance name: teardown and recreate change it. Ask the
control plane, which answers even when the VM is unreachable:

```bash
blaze run --tool_tag=codemindcli-extension --noshow_progress \
  //third_party/py/google/adk/_agents/adk_bot/deploy:status
```

It prints the deployment and the instance FQDN. Healthy is deployment
`status: 1` and instance `status: 3`; anything else means debug the deployment
before debugging a role. `$CPL list` is the fallback, but it only shows
capsules you own, so it will not show a teammate's deployment of the same bot.

```bash
$CPL bash {fqdn} 'pgrep -af sidecar_bin_'
```

Nine sidecars should appear: `adk-importer`, `adk-reviser`, `adk-fixer`,
`adk-ci-fixer`, `adk-triage`, `adk-distill`, `adk-digest`,
`adk-multi-repo-tracker`, `adk-rearm`. A missing one crashed — go read its log.
The `reviewer` role is not here at all; it is a separate deployment under
`groupagent-adk-review`.

## 2. Read a sidecar's logs

Each sidecar writes under its own directory, keyed by the id above:

```bash
$CPL bash {fqdn} 'D=/home/groupagent-adk-bot/.gemini/jetski/sidecar_data
                  ls -t $D/{sidecar_id}/logs/ | head -5
                  tail -100 $D/{sidecar_id}/logs/*.log'
```

Use `$CPL bash` rather than `$CPL exec` when the command contains a glob or a
pipe, so the remote shell expands it instead of your local one.

Grep for `Traceback`, `NameError`, `CalledProcessError`, and `HTTP Error 503`.
An importer log reaching `pr-import baseline seeded: N assignment(s)` proves
`gh` works and the poll loop is live.

## 3. Staged binaries and the offline dep cache

The capsule has no package-registry access, so the test gate runs `uv sync`
offline against a cache staged at startup. Three files ship from the deploying
user's workspace and are deliberately not checked into google3:
`bin/uv`, `bin/gh`, and `uv-cache.tar.gz` (~386MB), all directly under
`third_party/py/google/adk/_agents/adk_bot/`.

```bash
$CPL bash {fqdn} 'ls /tmp/adkbot/bin/'   # must list: gh  uv
```

A missing `gh` is the failure that hides: every import dies with
`gh source not found`, while triage needs no `gh` and keeps running, so the
capsule reads as healthy while nothing lands. A missing or stale
`uv-cache.tar.gz` is a dependency-cache miss — the venv never builds, so
nothing is formatted or tested and CLs go out labelled `UNVERIFIED` instead of
green. Refresh it with `deploy/refresh_cache.sh` from a host that can reach
the registry.

## 4. Google Sheets

The `gsheets` CLI takes nested subcommands with positional arguments:

```bash
/google/bin/releases/gemini-agents-gsheets/gsheets readonly read \
  1y6xCLnMt2qC12mFtMsqFo9KOJYMyw2reIFPb8YDLSi8 "'Open Issues'!A1:J10"
```

That id is `_DEFAULT_SPREADSHEET_ID` in `adk_bot/sheets_utils.py`, also
overridable per-sidecar with `--spreadsheet_id`; read it from the source
rather than from memory, since a wrong-but-valid id reads an unrelated sheet
without erroring. `permission denied` means
`groupagent-adk-bot@google.com` has lost Editor access to the sheet.

## 5. CNS state snapshots

Dedup state lives in `/tmp` and dies with the capsule unless `_STATE_CNS_DIR`
in `deploy/adk_bot.py` is set — today `/cns/ig-d/home/groupagent-adk-bot/adkbot`,
with a per-role subdirectory. Two invariants the code already honours and
hand-written recovery must too: `fileutil mkdir -p` the parent before
`fileutil cp`, because CNS will not create it implicitly; and snapshot a live
sqlite db through sqlite's own online backup, not a raw `fileutil cp`, which
can capture a torn file if a worker writes mid-copy.

## 6. Verify a code change before it ships

Dry-running a role locally, exercising the offline `uv sync` gate against a
real CitC client, and running the unit suite are all in
[references/local-verification.md](references/local-verification.md). Do it
before deploying: most adk-bot breakages are an undefined symbol that only a
real import catches, and the capsule surfaces that as a silently missing
sidecar.

