# Write a catalog entry

An entry has two parts in the catalog repository: a reusable workflow, and its description in `catalog.yml`.

## The reusable workflow

Write `.github/workflows/<name>.yml`, triggered by `workflow_call` only:

```yaml
# SPDX-License-Identifier: Apache-2.0
#
# One paragraph: what it checks, why, and where it comes from.
name: example

on:
  workflow_call:
    inputs:
      level:
        description: How strict.
        type: string
        default: normal

permissions: {}
cache-mode: none

jobs:
  check:
    name: example
    runs-on: ubuntu-slim          # ubuntu-26.04 for heavier jobs
    timeout-minutes: 10
    permissions:
      contents: read
    steps:
      - uses: actions/checkout@v7.0.1
        with:
          persist-credentials: false
      - name: check
        env:
          LEVEL: ${{ inputs.level }}   # inputs and event text go through env, never straight into run
        run: example-tool --level "$LEVEL"
```

Every entry of the catalog meets these points:

- [ ] `permissions: {}` at the top, and the minimum each job needs, with a comment when a permission is not obvious.
- [ ] `cache-mode: none` at the top.
- [ ] `timeout-minutes` and an explicit runner label on each job.
- [ ] `persist-credentials: false` on checkout.
- [ ] Inputs and event text passed through `env:`.
- [ ] Actions pinned by exact tag, with the SHA in the lockfile. Tools pinned by version with a `# pin:` comment, and downloads checked against a SHA-256.
- [ ] harden-runner as the first step of a job with a write token or `id-token: write` (rule R13), in block mode once its endpoints are measured and in audit mode until then.
- [ ] No version published less than 7 days ago.
- [ ] zizmor and actionlint report nothing.

## The entry in catalog.yml

```yaml
  example:
    description: One sentence, shown by init and in the reference.
    stacks: [github-actions]         # init suggests the entry when this stack is detected
    triggers:
      pull_request:                  # no path filter, because the job runs behind the gate
      push:
        branches: [main]
    permissions:                     # granted by the caller job, and must cover the workflow's jobs
      contents: read
    inputs:
      level: {type: string, default: normal, description: How strict.}
```

The optional fields are `if`, `schedule`, `kind: brick`, `status: planned`, `managed-by`, `trigger-comment`, `egress`, `excludes`, and `grants` on a boolean input. The [catalog format](../reference/catalog-format.md) describes each of them.

## Teach adopt to recognize it

If repositories already do this job in a hand-written workflow, add a signature to `SIGNATURES` in `src/actionshelf/adopt.py` and list the `with:` keys to carry over in `INPUT_SOURCES`. Add a test based on a real workflow.

## Check and try the entry

```console
$ actionshelf catalog-check ../actionshelf-catalog
catalog ok
$ actionshelf doctor -C ../actionshelf-catalog
$ actionshelf sync --catalog-dir ../actionshelf-catalog --dry-run --diff
```

`catalog-check` finds the mistakes that would otherwise only show up when a caller runs: an input the workflow does not declare or declares with another type, a job that asks for a permission the entry does not grant, or a workflow without `permissions: {}` at the top. The catalog's CI runs it on every pull request.

Then [release the catalog](release-the-catalog.md).
