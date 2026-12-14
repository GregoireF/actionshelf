# 0012: Continuous rule numbers, rule R13, and the Dependabot time zone

Status: accepted on 2026-12-10.

## Continuous rule numbers

The rules of `doctor` had grown with gaps in their numbers, and with one number used twice, since R11 covered both timeouts and concurrency. A finding should name one rule, and the list should read in order, so the rules are numbered again from R1 to R13.

| Before | Now | Rule |
|---|---|---|
| R1 to R6 | R1 to R6 | Unchanged. |
| R8 | R7 | `cache-mode: none` in workflows that sign or publish. |
| R11 | R8 | `timeout-minutes` on every job. |
| R11 | R9 | A `concurrency` group. |
| R13 | R10 | Dependabot with a cooldown. |
| R15 | R11 | AI agents started by untrusted content. |
| R17 | R12 | Explicit runner labels. |
| | R13 | harden-runner first in jobs with a write or OIDC token. |

actionshelf has not been released, so no repository holds an `ignore[...]` comment with an old number. The earlier records use the new numbers, and their decisions are unchanged.

## Rule R13: harden-runner in jobs that hold a write token

A job that holds a write or OIDC token must start with `step-security/harden-runner`. The compromise of tj-actions/changed-files in March 2025 ([GHSA-mrrh-fwg8-r2c3](https://github.com/advisories/GHSA-mrrh-fwg8-r2c3), CVE-2025-30066) printed CI secrets into public logs, and it was found because harden-runner flagged an unexpected network call. A step that runs before harden-runner is not watched, which is why the rule asks for the first step.

The rule has no automatic fix. Choosing between audit and block mode, and listing the endpoints for block mode, needs a run on a real runner. A job that only calls a reusable workflow is not checked, because the called workflow's own jobs are.

The rule found two catalog workflows without harden-runner, `codeql` and `scorecard`, which hold `security-events: write`. Both now run it in audit mode until their endpoints are measured on the sandbox. On the sandbox, the `sarif` job of `p6-callee.yml` is ignored with its reason, since the probe only checks whether GitHub accepts the run and the job never runs.

## The time zone of the Dependabot slot

The `solo-safe` profile used to write `timezone: Europe/Paris` into every `dependabot.yml`. A time zone is a property of the people who review the pull requests, not of the tool, so it becomes the manifest option `dependabot.timezone`. It takes any IANA name and defaults to `UTC`, which is Dependabot's own default.

## catalog-check requires permissions: {} at the top

`catalog-check` now fails on a catalog workflow without `permissions: {}` at the top. A called workflow is capped by its caller, but its own top-level block is what keeps a job that forgets its `permissions:` from getting the caller's whole grant.

## Evidence

The tests cover each part: the renumbered rules and fixes in `tests/test_rules.py`, `tests/test_fix.py` and `tests/test_cli.py`, R13 with and without a write token and on a reusable workflow call in `tests/test_rules.py`, and the time zone and a catalog workflow without top-level permissions in `tests/test_sync.py`.

`doctor` reports no finding on actionshelf, actionshelf-catalog and actionshelf-action, and `catalog-check` passes on the catalog.
