# 0001: Separate repositories for the tool, the catalog and the action

Status: accepted on 2026-11-29, revised on 2026-11-30.

## Decision

| Repository | Contents | Released as | Used as |
|---|---|---|---|
| `actionshelf` | The Python CLI and library. | A PyPI package, with trusted publishing. | `uvx actionshelf ...`, on a machine or in a `run:` step. |
| `actionshelf-catalog` | The reusable workflows and their `catalog.yml` index. | Immutable GitHub releases. | `uses: GregoireF/actionshelf-catalog/.github/workflows/<name>.yml@<full commit SHA> # vX.Y.Z` |
| `actionshelf-action` | One root `action.yml` that runs the CLI. | A GitHub Marketplace listing. | `uses: GregoireF/actionshelf-action@vX.Y.Z` in a step, with its SHA in the lockfile. |

The revision of 2026-11-30 changed two things. Callers pin the catalog by commit SHA, because the lockfile does not pin calls to reusable workflows ([0010](0010-pinning.md)). The action has exact, immutable tags and no moving `v1` tag, so the tag a user reviewed is the code they run.

Live tests run in GregoireF/sandbox, the account's shared test repository, which ships nothing. Each catalog release runs there on real runners before it is tagged ([release the catalog](../how-to/release-the-catalog.md)).

The CLI is the program, the catalog is what it installs, and the action is how other people find it and run it in their CI.

## Why the tool and the catalog are separate

Callers pin a catalog release, and Dependabot opens one pull request per repository for each release. If the CLI and the catalog shared a repository, every CLI patch would also be a catalog release, and every repository would get a pull request although none of its workflows changed.

Lockfiles are also per repository. GitHub's documentation says that "dependencies of reusable workflows are covered by the lockfile of the repository where the reusable workflow is defined" ([workflow dependency lockfiles](https://docs.github.com/en/actions/concepts/security/workflow-dependency-lockfiles)), so the catalog needs its own lockfile and its own release cycle.

Finally, publishing to PyPI needs `id-token: write`. Keeping it in another repository than the catalog releases keeps each token within one repository and one environment.

## Why the action has its own repository

The Marketplace lists actions, never reusable workflows, and it needs one root `action.yml` per repository ([publishing actions in GitHub Marketplace](https://docs.github.com/en/actions/how-tos/create-and-publish-actions/publish-in-github-marketplace)). The catalog cannot be listed, and the root of the CLI repository belongs to the Python package.

Comparable tools make the same split: zizmor and `zizmorcore/zizmor-action`, uv and `astral-sh/setup-uv`, ruff and `astral-sh/ruff-action`, twine and `pypa/gh-action-pypi-publish`. Each of these action repositories has one root `action.yml`.

The action adds a way to find actionshelf, not a feature. Someone who searches the Marketplace can run `actionshelf doctor` in their CI without adopting this catalog. The catalog's own workflows call the CLI directly, so the action is not on their path.

Other Marketplace actions that were considered, for lockfile review, failure triage and signed feeds, are separate projects and not part of actionshelf.
