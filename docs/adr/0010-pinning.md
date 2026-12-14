# 0010: How the catalog pins what it runs

Status: accepted on 2026-11-29, corrected the same day for reusable workflows, updated on 2026-12-10.

## Decision

| What | How it is pinned | Who moves it |
|---|---|---|
| Actions used in the catalog's reusable workflows | An exact tag in the YAML, such as `actions/checkout@v7.0.1`, and its SHA in `.github/workflows/actions.lock`. | Dependabot, which also updates the lockfile. |
| The catalog in a repository | A full commit SHA in each caller, with the version in a comment (`...@<sha> # v0.1.0`). The manifest keeps the version. | Dependabot, and `sync` follows it. |
| Tools run with `go run` or `go install`, such as ship-it | The module version (`@v0.1.2`) and a `# pin: ship` comment. | A person, once the cooldown has passed. |
| Downloaded binaries: gitleaks, hadolint and addlicense | The version, and a SHA-256 checked with `sha256sum --check --strict`. | A person, once the cooldown has passed. |

A new version is adopted only once it is 7 days old, the same cooldown Dependabot applies. On 2026-11-29, for example, zizmor-action v0.9.2, 5 days old, and sbom-action v0.24.4, 6 days old, were left for later.

## Why a lockfile, and not tags alone

In March 2026, an attacker force-pushed 75 of the 76 version tags of `aquasecurity/trivy-action`, and those of `setup-trivy`, to commits that stole CI credentials. Every workflow that referenced one of those tags ran the malicious code for up to 12 hours ([GHSA-69fq-xp46-6x23](https://github.com/aquasecurity/trivy/security/advisories/GHSA-69fq-xp46-6x23), [Snyk analysis](https://snyk.io/articles/trivy-github-actions-supply-chain-compromise/)). A lockfile records the SHA each tag pointed to when it was reviewed, so a moved tag no longer matches and `gh actions-lock --verify` fails. GitHub calls the lockfile "the strongest protection available, and supersedes SHA pinning" ([secure use](https://docs.github.com/en/actions/reference/security/secure-use)).

## Why callers pin the catalog by SHA

The first version of this record pinned the catalog by tag in each caller, on the assumption that the caller's lockfile covered it. It does not. GitHub's documentation says that the lockfile "doesn't pin calls to reusable workflows (`jobs.<job_id>.uses`)" and that, "to pin a reusable workflow, reference it by its full commit SHA". The dependencies inside a reusable workflow are covered by the lockfile of the repository that defines it ([workflow dependency lockfiles](https://docs.github.com/en/actions/concepts/security/workflow-dependency-lockfiles)).

Every generated caller therefore writes `uses: <catalog>/.github/workflows/<entry>.yml@<full SHA> # <version>`, the format Dependabot updates for reusable workflows. The manifest keeps the readable version. `sync` resolves it with `git ls-remote`, which needs no token, reuses the SHA already in the callers when the version did not change, and follows a Dependabot bump to a newer version.

The catalog keeps its own `actions.lock`, because a repository that requires a lockfile blocks calls to a reusable workflow from a repository that has none. `doctor` reports any reusable workflow of another repository that is not called by a full SHA (rule R2).

## Checked on the catalog on 2026-11-29

`gh actions-lock`, from the github/gh-actions-lock extension, wrote `.github/workflows/actions.lock` and changed no workflow. The lock includes transitive dependencies, such as `actions/setup-go` through ship-it's check-title action and `github/codeql-action` through zizmor-action.

zizmor 1.32.0 treats locked actions as pinned when it runs in a git checkout, where it finds the lockfile from the repository root. It reported 49 `unpinned-uses` findings without the lockfile and none with it. The six other findings were the intended `./` calls of the catalog's own CI, which are now ignored with their reason.

actionlint 1.7.12, with shellcheck 0.11.0 on every `run:` block, reported nothing except the `ubuntu-26.04` label, which actionlint does not know yet. The `zizmor` entry ignores that one message.

`actionshelf doctor` reported no finding, and `actionshelf catalog-check` passed.

## Why binaries rather than their actions

`gitleaks/gitleaks-action` has been under a commercial license since v2 and calls keygen.sh to check it, so organizations need a key. The gitleaks binary is under MIT.

hadolint and addlicense are run from their release binaries for the same reason as gitleaks: one file, checked against a SHA-256, with no third-party action in between. hadolint publishes no checksum file, so the SHA-256 in `container.yml` was computed from the release binary when it was reviewed.
