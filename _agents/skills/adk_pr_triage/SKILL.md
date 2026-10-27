---
name: adk-pr-triage
description: >-
  Read-only evaluation of a pull request on the google/adk-python repository:
  gates on the contributor's CLA check, then reads the PR conversation and diff
  and reports on correctness, justification, scope, and architectural fit with
  an accept, reject, or revise recommendation. Use when asked to triage,
  evaluate, or review a PR, judge whether an external contribution should be
  accepted, or check whether a PR author has signed the CLA. Don't use for
  issues, which are handled by `adk-issue-triage`; and don't run the import
  here — hand a PR that should land to `adk-pr-to-cl`.
---

# ADK pull request triage

Evaluate one pull request against the current ADK source and recommend accept,
reject, or revise. A human makes the final call, so the only output is a report.

## Boundaries

Stay read-only on GitHub: no `gh pr comment`, `gh pr review`, `gh pr merge`,
`gh pr edit`, `gh pr close`, `gh pr reopen`. Anything posted under this account
is visible to the contributor immediately and cannot be unsent. `gh pr checkout`
is out too — it rewrites the local branch, and the analysis in step 3 needs the
workspace on the baseline the PR is proposed against.

Reach GitHub only through `gh`, which is already authenticated. `curl` and
`wget` carry no credentials and the agent sandbox blocks raw egress. This limit
is about shell commands only: `code_search` and `view_file` are workspace tools
and step 3 depends on them.

## 1. Gate on the CLA

Google cannot merge a contribution from an author who has not signed the CLA, so
check that before spending the analysis on the diff:

```bash
gh pr view {pr_number} --repo google/adk-python --json statusCheckRollup \
  --jq '.statusCheckRollup[] | select(.name == "cla/google" or .context == "cla/google")'
```

Current PRs report the CLA as a CheckRun, which carries `name` and `conclusion`;
the selector also matches the StatusContext shape, which carries `context` and
`state`. Proceed only when the matched entry is `SUCCESS`.

If the selector matches nothing, or the status is `FAILURE`, `PENDING`,
`EXPECTED`, or `ERROR`: stop calling tools, report that the CLA is unsigned or
still running, and skip the remaining steps. For a human-readable view of every
check, `gh pr checks {pr_number} --repo google/adk-python` prints them as a
table.

## 2. Read the conversation and the diff

```bash
gh pr view {pr_number} --repo google/adk-python --json title,body,comments,reviews
gh pr diff {pr_number} --repo google/adk-python
```

## 3. Analyse against the workspace

Read the code the diff touches, not just the diff. Cover four things:

*   **What it changes.** The modified classes, methods, and execution paths, and
    which modules downstream of them are affected.
*   **Whether the problem is real.** Confirm the bug or gap still exists in the
    baseline with `code_search` and `view_file`. A PR against behaviour that was
    already fixed is the most common reject.
*   **Whether the solution is the right one.** Does it fix the root cause or the
    symptom? Is there an existing helper it duplicates? Is a narrower change
    available?
*   **Architectural fit.** Any breaking change to a public `google.adk` symbol
    needs a deprecation cycle first. New public classes, fields, and flags are
    permanent compatibility obligations — flag each one. Check the change
    against the node and workflow contracts described by the `adk-architecture`
    skill.

## 4. Write the report

```markdown
# PR Analysis Report: #{pr_number}

## Executive summary
One paragraph on purpose and overall quality, then:
*   **Recommendation**: ACCEPT | REQUEST CHANGES | REJECT

## Findings
3-6 bullets, most important first, each citing `path/to/file.py:LINE`. Name new
public surface and any missing test coverage explicitly. Do not restate the
diff.
```

## 5. Offer the import

Only after the report, and only if the recommendation is accept: ask whether to
import the PR into a new changelist, into an existing one (ask for its number),
or not at all. On yes, hand off to the `adk-pr-to-cl` skill and let it run the
import — it owns the Copybara commands and the pre-import PR state and
assignment checks.
