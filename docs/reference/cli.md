# Command line

```text
actionshelf [-C REPO] <command> [options]
```

`-C, --repo REPO` sets the repository root, which is the current directory by default. `--version` prints the version.

## Exit status

| Status | Meaning |
|---|---|
| 0 | Success, nothing to report. |
| 1 | `doctor` or `check` found something, `sync --check` found a file out of date, `sync` or `adopt` hit a conflict, or `init` found an existing manifest. |
| 2 | The command could not run with what it was given: a missing or malformed manifest, catalog or policy file, an unknown entry, an input of the wrong type, or a wrong option. The message starts with `error:`. |

## detect

Prints the detected stacks and Dependabot ecosystems as JSON. In a git repository only tracked files count. The `examples/`, `testdata/` and `fixtures/` directories are ignored, and a Cargo, uv or .NET workspace at the root covers its members. A `pyproject.toml` with a `uv.lock` next to it, or at the root, is a `uv` project. Without one it is a `pip` project.

## init

| Option | Effect |
|---|---|
| `--catalog OWNER/REPO@REF` | The catalog to point at, `GregoireF/actionshelf-catalog@v0.1.0` by default. |
| `--dry-run` | Prints the manifest instead of writing it. |
| `--force` | Overwrites an existing manifest. |

Writes `.github/actionshelf.yml` with the entries every repository gets and those of the detected stacks.

## add and remove

```text
actionshelf add <entry>...
actionshelf remove <entry>...
```

Adds entries to `workflows:` or removes them. Comments and every other line of the manifest stay as they are, and a list written on one line stays on one line.

## doctor

| Option | Effect |
|---|---|
| `--format text\|json\|github` | `github` prints one workflow command per finding, shown as an annotation on the pull request. |
| `--fix` | Fixes R5, R7, R8, R9 and R12 in hand-written files, then reports what is left. |
| `--rules R12,R8` | With `--fix`, fixes only these rules. |
| `--timeout N` | With `--fix`, the `timeout-minutes` value R8 adds, 30 by default. |

Checks every file in `.github/workflows/` and `.github/dependabot.yml` against the [rules](rules.md). Without `--fix` it writes nothing. Generated files are never fixed, because the fix belongs in the catalog.

## check

| Option | Effect |
|---|---|
| `--format text\|json` | `json` prints `{"ok": ..., "checks": [...]}`, one object per check with its status and details. |
| `--catalog-dir PATH`, `--catalog-sha SHA`, `--repo-name NAME` | As for `sync`. |

Runs every read-only check that applies to the repository and gives one verdict: the `doctor` rules, the generated files against the manifest (as `sync --check`) when there is a manifest, and `catalog-check` when the repository holds a `catalog.yml`. A check that does not apply is reported as `skip`. Exits 1 when a check fails. This is the command a scheduled conformance job runs on every repository.

## sync

| Option | Effect |
|---|---|
| `--catalog-dir PATH` | Reads `catalog.yml` from a local checkout instead of the manifest's ref. |
| `--catalog-sha SHA` | The commit the manifest's catalog version points to, for offline use. By default it is resolved with `git ls-remote`, or reused from the existing callers. |
| `--repo-name NAME` | The name used to spread schedules, the directory name by default. |
| `--check` | Writes nothing, and exits 1 if anything is out of date. |
| `--dry-run` | Writes nothing. |
| `--diff` | Prints a unified diff of each change. |
| `--force` | Overwrites files edited by hand and hand-written files with a generated name. |
| `-v, --verbose` | Also lists the files that did not change. |

Writes the files described in [generated files](generated-files.md), all of them or none.

## adopt

| Option | Effect |
|---|---|
| `--catalog-dir PATH` | Reads `catalog.yml` from a local checkout. |
| `--catalog-sha SHA` | As for `sync`. |
| `--repo-name NAME` | The name used to spread schedules. |
| `--dry-run` | Prints the plan and writes nothing. |

Matches hand-written workflows to catalog entries by what they do, updates the manifest with the entries, the inputs to carry over and the Dependabot settings, then runs `sync`. A hand-written file is replaced or deleted only when the catalog covers everything it did. Each decision is printed on its own line, starting with `adopt`, `partial`, `skip`, `create`, `update` or `delete`.

## baseline

| Option | Effect |
|---|---|
| `--level 1\|2\|3` | The highest maturity level to check, 1 by default. |
| `--github OWNER/REPO` | Also reads the repository settings with read-only `gh api` calls: visibility, branch rules, private vulnerability reporting and secret scanning push protection. |
| `--format text\|json` | `json` lists every control with its status and the reason. |
| `-v, --verbose` | Also lists the controls a person has to judge. |

Checks the repository against the [OpenSSF OSPS Baseline](https://baseline.openssf.org/), version 2026.08.28. The checklist is read from the official file shipped in the package, so every control cited exists. A control is `pass` or `fail` when the files, the workflows or the API can decide it, and `manual` otherwise. Exits 1 when a control fails.

## policy

| Option | Effect |
|---|---|
| `--enforcement active\|evaluate\|disabled` | `active` by default. GitHub documents `evaluate` as available on GitHub Enterprise only. |
| `--explain` | Lists each allowed event with the workflows that use it. |
| `--check POLICY_JSON` | Exits 1 if a workflow needs an event that the saved policy blocks. |

Prints the body of `POST /repos/{owner}/{repo}/actions/policies` (API version 2026-03-10). The body holds one `restrict_action_events` rule that allows exactly the events the repository's workflows use. `workflow_call` is left out, because a called workflow runs under its caller's event. Apply it with:

```console
$ actionshelf policy > policy.json
$ gh api -X POST repos/OWNER/REPO/actions/policies -H "X-GitHub-Api-Version: 2026-03-10" --input policy.json
```

## catalog-check

```text
actionshelf catalog-check [PATH]
```

Checks a catalog checkout, the current directory by default, for what would make its callers fail when they run:

- each entry has its reusable workflow, triggered by `workflow_call` only, with `permissions: {}` at the top;
- each input in `catalog.yml` is declared by the workflow with the same type, and the workflow requires no input the index does not know;
- each permission a job asks for is granted by the entry, since GitHub refuses a called job that asks for more than its caller grants;
- a job with harden-runner in block mode allows no endpoint outside the entry's `egress:` list.

Exits 1 when it finds a problem.

## schema

Prints the JSON Schema of the manifest. Editors that read the `# yaml-language-server: $schema=` comment written by `init` use it for completion and validation.
