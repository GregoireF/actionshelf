# Generated files

| File | Written when | Contents |
|---|---|---|
| `.github/workflows/actionshelf.yml` | At least one entry runs on `pull_request` with no path or branch filter. | One job per such entry, and `gate`. |
| `.github/workflows/<entry>.yml` | For each other entry. | One job that calls the entry. |
| `.github/dependabot.yml` | `dependabot.profile` is `solo-safe`. | The profile. |

Every file starts with the ownership header described in [ownership](../explanation/ownership.md). Callers pin the catalog by its full commit SHA, with the version in a comment. The lockfile does not pin calls to reusable workflows, so the SHA is what pins them, and Dependabot updates the SHA and the comment together ([ADR 0010](../adr/0010-pinning.md)). `sync` resolves the manifest's version with `git ls-remote`, which needs no token, or takes the SHA from `--catalog-sha` when offline.

## The grouped workflow

```yaml
name: actionshelf
on:
  pull_request:
    types: [opened, edited, synchronize, reopened]   # every type an entry needs
  push:
    branches: [main]
  merge_group:
  schedule:
    - cron: '13 5 * * 2'                             # codeql, weekly
permissions: {}
cache-mode: none
concurrency:
  group: actionshelf-${{ github.event_name }}-${{ github.event.pull_request.number || github.ref }}
  cancel-in-progress: true
jobs:
  zizmor:
    if: github.event_name == 'pull_request' || github.event_name == 'push' || github.event_name == 'merge_group'
    permissions: {contents: read, actions: read}
    uses: GregoireF/actionshelf-catalog/.github/workflows/zizmor.yml@9f2c5e1d8a7b4c3e6f0a1b2c3d4e5f60718293a4 # v0.1.0
  dco:
    if: github.event_name == 'pull_request'
    permissions: {contents: read}
    uses: GregoireF/actionshelf-catalog/.github/workflows/dco.yml@9f2c5e1d8a7b4c3e6f0a1b2c3d4e5f60718293a4 # v0.1.0
  gate:
    name: gate
    if: always()
    needs: [zizmor, dco]
    runs-on: ubuntu-slim
    timeout-minutes: 5
    permissions: {}
    steps:
      - uses: re-actors/alls-green@v1.3.0
        with:
          jobs: ${{ toJSON(needs) }}
          allowed-skips: zizmor, dco
```

The example is shortened. `sync` writes block mappings, not the one-line mappings shown here.

A job's `if:` limits it to the events and schedule of its entry, combined with the entry's own condition. A pull request job runs on every activity type of the workflow, even one its entry does not list, so that each pull request run checks everything before its `gate` passes ([ADR 0007](../adr/0007-grouped-workflow-and-gate.md)). A job that runs on every event of the workflow gets no `if:` for events. `merge_group` is added when an entry runs on `push`, and only those entries run in the merge queue.

## Other callers

```yaml
name: stale
on:
  schedule:
    - cron: '41 4 * * *'
  workflow_dispatch:
permissions: {}
cache-mode: none
concurrency:
  group: stale-${{ github.event.pull_request.number || github.ref }}
  cancel-in-progress: true
jobs:
  stale:
    permissions: {issues: write, pull-requests: write}
    uses: GregoireF/actionshelf-catalog/.github/workflows/stale.yml@9f2c5e1d8a7b4c3e6f0a1b2c3d4e5f60718293a4 # v0.1.0
```

A schedule falls between 02:03 and 06:56 UTC, never on the hour, at a minute and hour derived from the repository name. A caller triggered by `workflow_run` keys its group on `github.event.workflow_run.id` instead, since every such run comes from the default branch and would otherwise cancel the one before it.

## dependabot.yml with solo-safe

Each ecosystem gets:

- `directory`, or `directories` when the ecosystem is found in several places;
- a weekly schedule on a weekday and at a time between 04:03 and 06:56, both derived from the repository name, in the time zone set by `dependabot.timezone` (UTC by default);
- `cooldown.default-days: 7`;
- a group named `<ecosystem>-minor-and-patch` for minor and patch updates;
- a commit message prefix from the utils norms, with the scope: `👷 ci` for `github-actions`, `📦️ build` for the other ecosystems;
- the manifest's `labels`, `assignees`, `open-pull-requests-limit` and the `ignore` rules that apply to this ecosystem.
