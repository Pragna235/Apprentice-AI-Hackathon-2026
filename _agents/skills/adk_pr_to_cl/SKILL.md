---
name: adk-pr-to-cl
description: >-
  Imports a pull request from the public google/adk-python GitHub repo into a
  Google3 Piper changelist, using Copybara (the tool that keeps the Google3
  copy and the GitHub copy in sync). Use when pulling a PR into Google3 to
  review, build or test it, when importing an outside contributor's patch,
  when refreshing an existing CL with newer commits from the same PR, or on a
  request like "pull down PR 1234". Don't use for exporting a Google3 change
  out to GitHub (submitting the CL does that), for judging whether a PR is
  worth importing (use adk-pr-triage), or for ordinary git branch checkouts.
---

# Import an ADK GitHub PR into a CL

Copybara reads the PR from `google/adk-python` and writes it into Piper as a
CL, applying the same path mapping and scrubbing that the outbound export
uses. The config is `third_party/py/google/adk/copy.bara.sky`; the workflow
these commands run is `github_pr_to_piper`.

## Before importing

1.  **The PR must be open.** Importing a merged or closed PR produces a CL
    nobody wants.

    ```bash
    gh pr view {pr_number} --json state --repo google/adk-python
    ```

    Stop and tell the user if the state is `CLOSED` or `MERGED`, unless they
    have explicitly asked to import it anyway.

2.  **The PR should be assigned to you.** The assignee is the shepherd who
    carries the CL through review, so importing someone else's PR quietly
    takes their work.

    ```bash
    gh api user --jq .login
    gh pr view {pr_number} --json assignees --repo google/adk-python
    ```

    If `gh` is missing or unauthenticated, stop and ask the user to install it
    or run `gh auth login`; do not work around it.

    If you are not in the assignee list, ask before changing it. Adding
    yourself alongside an existing assignee is usually wrong — the field is
    read as one owner — so replace them:

    ```bash
    gh pr edit {pr_number} --add-assignee "@me" \
      --remove-assignee "{comma_separated_current_assignees}" \
      --repo google/adk-python
    ```

    Drop `--remove-assignee` when the PR is unassigned. If the edit fails, stop
    and ask the user to sort out their `gh` permissions.

## Import into a new CL

Copybara may delete files under `--output-root`, so give every import its own
directory and remove it afterwards.

```bash
/google/bin/releases/copybara/public/copybara/copybara \
  third_party/py/google/adk/copy.bara.sky \
  github_pr_to_piper {pr_number} \
  --dry-run \
  --github-force-import \
  --output-root "$HOME/copybara_pr{pr_number}"

rm -rf "$HOME/copybara_pr{pr_number}"
```

`--dry-run` means "never submit to a main branch", not "change nothing": the
Piper destination still creates and uploads the CL. Keep the flag.

## Import into an existing CL

Reuse a CL rather than stacking a second one on the same PR. Either way, pass
and then delete `--output-root` exactly as above.

**Default — import straight into the remote CL.** Copybara writes to Piper and
updates the CL description itself:

```bash
/google/bin/releases/copybara/public/copybara/copybara \
  third_party/py/google/adk/copy.bara.sky \
  github_pr_to_piper {pr_number} \
  --destination-cl {cl_number} \
  --github-force-import \
  --output-root "$HOME/copybara_pr{pr_number}"
```

Then pull the result down: `g4 sync` in a CitC client, or
`hg update cl/{cl_number}` in a Fig one.

`--destination-cl` reuses the CL's client, so any other pending change in that
client that touches a file Copybara writes can be clobbered. Import into a
client that holds nothing else you care about.

**Escape hatch — write to your local files first.** Add `--local-client` (run
from your workspace's `google3/` root) when you need to inspect or build the
result before it reaches Piper. This path writes files only, so the CL
description is yours to write:

```bash
hg commit --amend -m "{description with BEGIN_PUBLIC/END_PUBLIC}"
hg upload
```

In a Piper client use `g4 change {cl_number}` (or Cider) instead.

## The CL description

On the two Copybara-written paths the description is generated for you: the
`BEGIN_PUBLIC` block is built from the PR's title, URL and body, and the
`ORIGINAL_AUTHOR` label recording the contributor is attached automatically.
Leave that label alone — the outbound export reads it back to credit them on
the GitHub commit.

Generated does not mean correct. The first public line is the PR title
verbatim, and contributor titles routinely break the team's rules in
[AGENTS.md](google3/third_party/py/google/adk/_agents/AGENTS.md): no trailing
period, no underscore in a conventional-commit scope (`feat(bot):`, not
`feat(adk_bot):`), a non-empty description after the colon, and no `b/`,
`go/` or `cl/` reference anywhere inside the public block, because GitHub
readers cannot follow them. Fix the description before mailing, and keep every
internal tag (`BUG=`, `TAG=`, `CONV=`) below `END_PUBLIC`.

## Gotchas

-   **`--github-force-import` skips the config's import gate**, which normally
    demands the `ready to pull` label, an approved head commit, and a passing
    `cla/google` check. That is what makes draft and unapproved external PRs
    importable — and what makes it your job to confirm the PR is one the team
    wants.
-   **Resolve merge conflicts on GitHub, not in Google3.** A stale PR fails the
    import; ask the contributor to rebase, or merge `main` into the branch
    there. A conflict fixed only inside the CL is invisible to the PR and comes
    back on the next import.
-   **Do not edit the imported code** in the CL or the workspace without
    confirming with the user. The CL is meant to be the PR; unannounced edits
    make the review a review of something else.
-   **Read the generated CL in Critique before mailing.** Copybara does not
    reverse every internal-to-external transformation, so check that no
    internal-only file was silently modified or deleted.
