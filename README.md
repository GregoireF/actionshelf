# actionshelf

[![ci](https://github.com/GregoireF/actionshelf/actions/workflows/ci.yml/badge.svg)](https://github.com/GregoireF/actionshelf/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/GregoireF/actionshelf?sort=semver)](https://github.com/GregoireF/actionshelf/releases)
[![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue)](LICENSE)
[![SLSA Build Level 2](https://slsa.dev/images/gh-badge-level2.svg)](SECURITY.md#verifying-a-release)

> Status: pre-alpha. Releases are on GitHub; PyPI comes next.

actionshelf keeps one catalog of workflows and one small manifest per repository. From the manifest it writes short caller workflows that point at the catalog, and Dependabot keeps them current. It can take over the workflows a repository already has without dropping anything they do, and it checks every workflow against a set of rules, each backed by a published source.

## Why

Most repositories need some of the same GitHub Actions workflows. One needs CodeQL, another a container build, and all of them need zizmor, a signed-off history and Dependabot. Copying those workflows from repository to repository means fixing each copy by hand.

## Install

Until actionshelf is on PyPI, install the wheel of its GitHub release with [uv](https://docs.astral.sh/uv/), after checking that its release workflow built it:

```console
$ gh release download v0.1.1 --repo GregoireF/actionshelf --pattern '*.whl'
$ gh attestation verify actionshelf-0.1.1-py3-none-any.whl --repo GregoireF/actionshelf
$ uv tool install ./actionshelf-0.1.1-py3-none-any.whl
```

The guides write `uvx actionshelf`; with the installed tool, write `actionshelf`. [Verifying a release](SECURITY.md#verifying-a-release) also covers the SBOM.

## Quick start

One manifest per repository lists the catalog entries it uses:

```yaml
# .github/actionshelf.yml, the only CI file you edit
version: 1
catalog: GregoireF/actionshelf-catalog@v0.1.0
workflows:
  - zizmor
  - secrets
  - pr-title
  - changelog
  - dependency-review: {fail-on-severity: high}
dependabot:
  profile: solo-safe
  automerge: [patch, minor]
```

```console
$ actionshelf init          # write the manifest from what the repository contains
$ actionshelf adopt         # hand the workflows the catalog covers over to it
$ actionshelf doctor --fix  # fix what can be fixed, report the rest
$ actionshelf sync --check  # in CI, fail when the generated files are out of date
```

## What you get

Every pull request check runs as a job of one generated workflow, `.github/workflows/actionshelf.yml`, which ends with a `gate` job. Your branch ruleset requires `gate` and nothing else, with or without a merge queue.

A fix made once in the catalog reaches each repository as a single Dependabot pull request, which merges itself when `gate` passes.

`adopt` recognizes existing workflows by what they do, not by their file name. It moves their settings into the manifest and leaves alone any workflow that does more than the catalog entry.

Generated files carry a hash of their content. If someone edits one by hand, `sync` reports a conflict instead of overwriting the edit.

Actions are pinned by exact tag and locked by SHA in `actions.lock`, new versions wait 7 days before they are adopted, and downloaded tools are checked against a SHA-256.

## Commands

| Command | What it does |
|---|---|
| `detect` | Lists the stacks and Dependabot ecosystems of the repository. |
| `init` | Writes a first manifest with the entries that fit the repository. |
| `add`, `remove` | Edit the list of entries in the manifest and keep its comments. |
| `sync` | Writes the callers and `dependabot.yml`. `--check` only reports. |
| `adopt` | Replaces or deletes the hand-written workflows the catalog fully covers. |
| `doctor` | Checks every workflow against the rules. `--fix` repairs what it safely can. |
| `baseline` | Checks the repository against the OpenSSF OSPS Baseline. |
| `policy` | Computes the smallest set of events the workflows need, as an Actions policy. |
| `catalog-check` | Checks a catalog checkout for mistakes that would break its callers. |
| `schema` | Prints the JSON Schema of the manifest. |

The [command reference](docs/reference/cli.md) lists every option.

## The catalog

[actionshelf-catalog](https://github.com/GregoireF/actionshelf-catalog) holds 24 entries. They cover security checks (zizmor, actions-lock, CodeQL, dependency review, secrets, Scorecard), the pull request conventions of [ship-it](https://github.com/GregoireF/ship-it) (title, branch, sign-off, changelog, authorship), license headers and REUSE, container builds, Dependabot auto-merge, housekeeping (stale threads, disabled schedules, old deployments) and release provenance. The [catalog reference](docs/reference/catalog-entries.md) describes each entry.

## Documentation

The documentation is published at <https://gregoiref.github.io/actionshelf/> and lives in [`docs/`](docs/index.md):

- [Tutorials](docs/tutorials/adopt-an-existing-repository.md) walk through a first adoption or a new repository.
- [How-to guides](docs/how-to/index.md) each solve one task.
- [Reference](docs/reference/index.md) covers the commands, the manifest, the catalog format, the entries and the rules.
- [Explanation](docs/explanation/index.md) gives the reasons behind the design.
- [Decision records](docs/adr/README.md) keep each decision with its evidence.

## How it edits YAML

actionshelf never reserializes a file you wrote. It finds the node to change with ruamel.yaml and edits only that part of the text, so comments, quotes and layout stay as they were. [ADR 0002](docs/adr/0002-yaml-editing.md) explains why. Files it generates are written whole by a small writer with a fixed layout.

## Development

```sh
uv sync
uv run pytest                                  # tests, doctests and documentation checks
uv run ruff check . && uv run ruff format --check .
uv run ty check
uv run --group docs zensical build --strict    # the site
```

actionshelf works alongside [zizmor](https://docs.zizmor.sh). zizmor audits one repository in depth; actionshelf keeps many repositories consistent with one catalog.

## Security

Report a vulnerability privately, as [SECURITY.md](SECURITY.md#reporting-a-vulnerability) describes. [Verifying a release](SECURITY.md#verifying-a-release) checks the provenance of the wheel and its SBOM.

## Contributing

[CONTRIBUTING.md](CONTRIBUTING.md#what-a-pull-request-needs) lists what a pull request needs, and how the documentation is written.

## License

The code is under Apache-2.0 and the documentation under CC-BY-4.0. `REUSE.toml` gives the license of every file, and [ADR 0004](docs/adr/0004-license.md) explains the choice.
