# The catalog index: catalog.yml

`catalog.yml` sits at the root of a catalog repository. Each entry it lists has a reusable workflow at `.github/workflows/<entry>.yml`, triggered by `workflow_call`.

```yaml
version: 1
entries:
  <name>:
    description: One sentence.
    stacks: [github-actions]
    if: vars.CODE_SCANNING == 'true'
    kind: workflow
    status: stable
    managed-by: dependabot.automerge
    trigger-comment: "zizmor: ignore[dangerous-triggers] reason"
    egress: [api.github.com:443]
    excludes: [scorecard-publish]
    triggers:
      pull_request:
        types: [opened, synchronize, reopened]
      push:
        branches: [main]
      schedule: weekly
      workflow_run:
        workflows: auto
        types: [completed]
    permissions:
      contents: read
    inputs:
      <input>: {type: string, default: x, description: ..., grants: {security-events: write}}
```

## Entry fields

| Field | Required | Meaning |
|---|---|---|
| `description` | Yes | One sentence, shown by `init` and in the reference. |
| `triggers` | Yes | The triggers of the caller. A brick has `{}`. |
| `stacks` | No | `init` suggests the entry when one of these stacks is detected. |
| `permissions` | No | What the caller job grants. The called workflow never gets more. |
| `inputs` | No | The inputs a manifest may set. `type` is `string`, `number` or `boolean`. |
| `if` | No | The condition of the caller job. |
| `kind` | No | `workflow`, the default, or `brick` for a workflow called from the repository's own workflows. The manifest refuses a brick. |
| `status` | No | `stable`, the default, or `planned` for an entry that waits for a dependency release. `sync` refuses a planned entry. |
| `managed-by` | No | The manifest setting that adds the entry by itself, such as `dependabot.automerge`. |
| `trigger-comment` | No | A comment written on the first trigger line of the caller. |
| `egress` | No | The network endpoints (`host:port`) the entry's jobs reach, measured on a runner. A job with harden-runner in block mode may allow only these. An empty list means not measured yet, and harden-runner stays in audit mode. |
| `excludes` | No | Entries that do the same job another way. A manifest lists at most one of them. |

## Trigger values that actionshelf resolves

| Value | Becomes |
|---|---|
| `schedule: daily`, `weekly` or `monthly` | A cron derived from the repository and entry names, between 02:03 and 06:56 UTC. |
| `workflow_run.workflows: auto` | The `name:` of every other workflow in the repository. |

## Which file an entry goes to

An entry triggered by `pull_request` without a path or branch filter becomes a job of `.github/workflows/actionshelf.yml`, behind the gate. Any other entry gets its own `.github/workflows/<name>.yml`. [Generated files](generated-files.md) shows both.

## Input grants

On a boolean input, `grants` lists the permissions the caller job adds when the input is true. An entry then asks for a write permission only when the feature that needs it is turned on.
