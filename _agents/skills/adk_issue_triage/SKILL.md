---
name: adk-issue-triage
description: >-
  Read-only triage of a GitHub issue on the google/adk-python repository: reads
  the issue and its comments, checks the current source to see whether the
  request is already implemented, judges whether it is outdated or
  architecturally unfeasible, and produces a keep-open or close recommendation
  with code evidence plus a draft close comment. Use when asked to triage an
  issue, check whether a reported bug is still valid or already fixed, decide
  whether an issue should be closed, or weigh a feature request against the
  current design. Don't use for pull requests, whose CLA, conversation and diff
  are handled by `adk-pr-triage`; don't use to import a contribution into a
  changelist, which is `adk-pr-to-cl`; and don't use to write the fix itself.
---

# ADK issue triage

Evaluate one GitHub issue against the current ADK source and recommend close or
keep-open. A human makes the final call, so the only output is a report.

## Boundaries

Stay read-only on GitHub: no `gh issue comment`, `gh issue close`, `gh issue
edit`. A comment posted under this account is visible to the reporter
immediately and cannot be unsent, and the verdict here is a recommendation that
has not been reviewed yet.

Reach GitHub only through `gh`, which is already authenticated. `curl` and
`wget` carry no credentials and the agent sandbox blocks raw egress.

Ground every claim in the source with `code_search` and `view_file`. "This looks
supported" with no file and line is the failure this skill exists to prevent.

## 1. Read the issue

```bash
gh issue view {issue_number} --repo google/adk-python --json title,body,comments
```

Extract the reported behaviour or requested feature, the reproduction steps, and
any comment claiming it is already fixed, superseded, or rejected.

## 2. Check whether the current source already handles it

Search the workspace for the classes, methods, config fields, and error strings
named in the issue, then read those implementations. Reporters are usually on an
older release, so "already fixed" is the most common true verdict — compare
against `version.py` for the version the workspace is actually on.

## 3. Check architectural feasibility

If nothing implements it, decide whether it can be. The `adk-architecture` skill
covers the node and workflow contracts; `open_source_workspace/AGENTS.md` gives
the component overview. Treat a request as unfeasible when it needs a breaking
change to a public `google.adk` symbol outside a deprecation cycle, when it
requires escaping the agent's sandbox or credential boundary, or when it
contradicts the graph orchestration contract in `workflow/_base_node.py`.

## 4. Write the report

Follow a report template the caller supplies if there is one — the automated
triage worker passes its own and adds fields this template does not have.
Otherwise:

```markdown
# Issue Triage Report: #{issue_number}

## Executive summary
*   **Issue**: https://github.com/google/adk-python/issues/{issue_number} — {title}
*   **Recommendation**: CLOSE (Already Supported) | CLOSE (Question / How-to
    Answered) | CLOSE (Unfeasible) | CLOSE (Outdated) | KEEP OPEN (Valid
    Bug/Feature)

## Rationale and evidence
The deciding fact in one paragraph, then `path/to/file.py:LINE` citations for it:

*   Already supported — where it is implemented, and why that covers the whole
    request rather than a neighbouring case.
*   Question / how-to answered — the answer itself, with a runnable snippet.
*   Unfeasible — the specific design contract or public API guarantee it breaks.
*   Outdated — the deprecation or replacement that superseded it (for example
    `SequentialAgent`, which is deprecated in favour of `Workflow` but still
    present), or evidence the behaviour no longer reproduces on this version.
*   Keep open — confirm the gap and name the code that would have to change.

## Proposed close comment
Only when recommending a close. Polite, self-contained, copy-pasteable.
```

## 5. Stop

Present the report and wait. Do not edit the codebase, open a changelist, or
touch the issue.
