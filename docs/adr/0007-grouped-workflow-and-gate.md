# 0007: One grouped pull request workflow behind a gate

Status: accepted on 2026-11-29.

## Context

A ruleset that requires ten checks by name breaks each time a check is renamed, added or skipped. GitHub can only make a job wait for other jobs (`needs:`) inside the same workflow, so a single gate cannot watch ten separate caller files.

## Decision

`actionshelf sync` writes every entry triggered by `pull_request` without a path or branch filter as a job of one workflow, `.github/workflows/actionshelf.yml`, and adds a `gate` job:

```yaml
gate:
  if: always()
  needs: [zizmor, actions-lock, secrets, pr-title, dco, ...]
  steps:
    - uses: re-actors/alls-green@v1.3.0
      with:
        jobs: ${{ toJSON(needs) }}
        allowed-skips: zizmor, actions-lock, secrets, pr-title, dco, ...
```

The workflow runs on every trigger its entries need, and each job keeps its own. A job's `if:` limits it to its events and its own cron, read from `github.event.schedule`. On `pull_request`, every job runs on every activity type of the workflow, even one its entry does not list: `dco` runs again when the title is edited.

Any job may be skipped. A job skipped because of its event, because `CODE_SCANNING` is not set or because Dependabot opened the pull request is not a failure. A failed or cancelled job fails the gate.

`merge_group` is added as soon as one entry runs on `push`, because required checks must also run in a merge queue. The entries that check code, which are those that run on `push`, run there, and the entries that read the pull request itself, such as its title, body or branch, are skipped.

Entries with a path filter (`links`), with schedules only (`stale`), on `workflow_run` (`heal`) or on `push` filtered by path (`labels`) keep their own caller.

The ruleset of each repository requires one check, `gate`.

## Evidence

zizmor's own CI uses `re-actors/alls-green` as its single required check, as the survey of 16 reference projects on 2026-11-29 found. GitHub documents that a required check must run on `merge_group` for a merge queue to work ([managing a merge queue](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/configuring-pull-request-merges/managing-a-merge-queue)).

`tests/test_sync.py` checks that the gate needs every grouped job, that no job filters pull request activity types, that schedules are kept per job, that only code checks run on `merge_group`, and that every generated workflow has no `doctor` finding.

## Consequences

Moving from one file per entry to the grouped layout needs no manual step. The old generated callers were not edited, so `sync` deletes them.

A repository with its own required checks, such as a `ci.yml`, adds them to the ruleset next to `gate`, or ends its own workflow with an alls-green job.

## Amendment, 2026-12-14: no activity-type filter on pull requests

The first version limited each job to its entry's activity types, so a title edit started a run where `dco`, `zizmor` and the other code checks were skipped. Every job may be skipped, so that run's `gate` passed. GitHub reads the latest `gate` result of the head commit, and the concurrency group cancels the older run of the same event, so a pull request could become mergeable without its code checks: on GregoireF/templates#1, editing the body cancelled the `opened` run, and the `edited` run passed `gate` with every check skipped.

Each pull request run now runs every job, whatever its activity type. Its `gate` stands for the whole pull request, at the cost of running the code checks again when the title, the body or a label changes. A label set by a workflow with `GITHUB_TOKEN` starts no run, so `pr-labels` does not loop.
