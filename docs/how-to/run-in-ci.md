# Run actionshelf in CI

In CI, actionshelf only checks. Generating workflows from CI would need a token that can write to `.github/workflows/`, and the default `GITHUB_TOKEN` cannot get that permission. You run `sync` on your machine, and CI tells you when the result is out of date.

## With the Marketplace action

```yaml
name: actionshelf-check
on: pull_request
permissions: {}
cache-mode: none
concurrency:
  group: actionshelf-check-${{ github.event.pull_request.number }}
  cancel-in-progress: true
jobs:
  check:
    runs-on: ubuntu-slim
    timeout-minutes: 5
    permissions:
      contents: read
    steps:
      - uses: actions/checkout@v7.0.1
        with:
          persist-credentials: false
      - uses: GregoireF/actionshelf-action@v0.1.0
        with:
          command: doctor
```

Pin the exact tag and let `gh actions-lock` record its SHA. The action has no moving `v1` tag. Each release is an exact tag that cannot be moved, so the code you reviewed is the code you run.

| `command` | The job fails when |
|---|---|
| `doctor` (default) | A rule finds something. Each finding also appears as an annotation on the pull request. |
| `sync-check` | A generated file no longer matches `.github/actionshelf.yml`. |
| `baseline` | An OSPS Baseline control fails, up to the level given in `level` (1 by default). |
| `policy-check` | A workflow needs an event that the saved policy in `policy-file` would block. |

## Without the action

```yaml
      - uses: astral-sh/setup-uv@v10.4.2
        with:
          enable-cache: false
      - run: uvx actionshelf==0.1.0 doctor --format github
```

## Why a composite action

A Docker action was measured slower, both on a cold and a warm runner, and it would only run on Linux. [ADR 0008](../adr/0008-composite-action-not-docker.md) has the measurements.
