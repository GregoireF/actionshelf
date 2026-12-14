# The manifest: .github/actionshelf.yml

The manifest is the only CI file a repository edits by hand. `actionshelf schema` prints its JSON Schema, and an unknown field is an error.

```yaml
# yaml-language-server: $schema=https://raw.githubusercontent.com/GregoireF/actionshelf/main/schema/actionshelf.schema.json
version: 1
catalog: GregoireF/actionshelf-catalog@v0.1.0
workflows:
  - zizmor
  - dependency-review: {fail-on-severity: high}
dependabot:
  profile: solo-safe
  ecosystems: auto
  automerge: [patch, minor]
  timezone: Europe/Paris
  labels: [dependencies]
  assignees: [GregoireF]
  open-pull-requests-limit: 5
  ignore:
    - dependency-name: "@types/node"
      ecosystem: npm
      update-types: [version-update:semver-major]
```

## Top level

| Field | Type | Default | Meaning |
|---|---|---|---|
| `version` | int | `1` | The format version. |
| `catalog` | string | required | The catalog as `owner/repo@ref`. `sync` updates it when Dependabot bumps the callers. |
| `workflows` | list | `[]` | Entry names, or `{name: {input: value}}` to pass inputs. |
| `dependabot` | mapping | see below | The Dependabot settings. |

## dependabot

| Field | Type | Default | Meaning |
|---|---|---|---|
| `profile` | `solo-safe` or `manual` | `solo-safe` | With `manual`, `sync` never touches `dependabot.yml`. |
| `ecosystems` | `auto` or a list | `auto` | With `auto`, the ecosystems come from the detected stacks. `github-actions` is always added when the repository has workflows. |
| `automerge` | list of `patch`, `minor`, `major` | `[patch, minor]` | The update levels merged without review. `[]` turns auto-merge off and drops the `dependabot-automerge` entry. |
| `timezone` | string | `UTC` | The IANA time zone of the weekly update slot. |
| `labels` | list | `[]` | Labels added to every Dependabot pull request. |
| `assignees` | list | `[]` | Users assigned to every Dependabot pull request. |
| `open-pull-requests-limit` | int | Dependabot's default, 5 | The number of open pull requests per ecosystem. |
| `ignore` | list | `[]` | Rules with `dependency-name` (required), `ecosystem`, `versions` and `update-types`. |

## Inputs

The [catalog reference](catalog-entries.md) lists the inputs of each entry. `sync` rejects an unknown input, or a value whose type is not the declared `string`, `number` or `boolean`, and lists the inputs the entry accepts. A value equal to the default is not written into the caller.
