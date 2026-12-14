# Threat model of the catalog

This page goes through each reusable workflow of [actionshelf-catalog](https://github.com/GregoireF/actionshelf-catalog), riskiest first: what could go wrong, what stops it, and how that is proven. A "run-block test" is a test in the catalog's `tests/test_run_blocks.py`, which runs the workflow's real script against a fake `gh`.

## What every workflow shares

| Defense | Proof |
|---|---|
| `permissions: {}` at the top, each job asks for its own, and the caller can never grant more than `catalog.yml` lists. | `actionshelf catalog-check` fails when a job asks for more, or when the top-level `permissions: {}` is missing. |
| `cache-mode: none`, so no cache is restored or saved. | The SchemaStore schema and the `@actions/cache` source. Rule R7 for the workflows that sign or publish. |
| Actions pinned by exact tag with their SHAs in `actions.lock`, and the catalog pinned by full SHA in callers. | `gh actions-lock --verify`, rule R2. |
| Untrusted text reaches scripts only through `env:`. | zizmor's `template-injection` audit reports nothing. |
| `persist-credentials: false`, an explicit runner label and a timeout on each job. | `actionshelf doctor` reports nothing. |
| A job with a write or OIDC token starts with harden-runner, in block mode where `egress:` is declared. | Rule R13, and `catalog-check` holds block-mode allow lists to `egress:`. |

## Jobs that hold a write or OIDC token

| Workflow | Threat | Defense | Proof | Still open |
|---|---|---|---|---|
| dependabot-automerge | Someone pushes to a Dependabot pull request that has auto-merge turned on. | The `disarm` job turns auto-merge off and says who pushed. `automerge` requires Dependabot to be the sender of the event. | Run-block test | The permissions `--disable-auto` needs, to be measured on the sandbox. |
| | A dependency changes hands. | The `maintainer-changes` output of fetch-metadata stops auto-merge. | Run-block test | |
| | A lookalike name on the always-merge list. | Only the exact name, or the name followed by a path, matches. | Run-block test, with a `-evil` name refused. | |
| | Unsigned commits on a Dependabot branch. | fetch-metadata checks the author and the signature by default. | The `action.yml` of fetch-metadata v3.1.0. | |
| pr-labels | Untrusted pull request content in the job that holds the write token. | A `compute` job with a read token and the settings of the base branch, then an `apply` job with the write token, no checkout and no tool. | Run-block test, with injection attempts. | |
| | A label name that smuggles arguments. | Names must match `^[a-z]+/[A-Za-z0-9._-]{1,40}$`, or the step fails. | Run-block test, which found a case that passed silently. It is fixed. | |
| heal | An automatic retry of a run started by someone else's input. | Only `push`, `schedule` and `workflow_dispatch` runs of this repository are retried. | The `if:` was reviewed, and run-block tests cover retry, report and close. | |
| keepalive | Turning back on a workflow a maintainer turned off. | Only workflows disabled for inactivity are enabled, never those disabled by hand. | Script reviewed. | |
| stale | Closing issues in bulk. | At most 60 operations per run, exempt labels, and pull requests are never closed. | Inputs reviewed. | |
| labels | A pull request that rewrites the label taxonomy. | Runs only on `push` to `main`, with the settings from `main`. | Triggers reviewed. | Measure `egress:`, then switch to block mode. |
| scorecard-publish | An OIDC token in a workflow that does not need one. | The workflow is split. `scorecard` holds no OIDC token, and `scorecard-publish` follows the workflow restrictions of the Scorecard API. | The README of scorecard-action v2.6.0. | Measure `egress:`. |
| release-provenance | A poisoned build signed with a valid identity. | `cache-mode: none` across the workflow. SLSA provenance and an SPDX SBOM are attested, then verified at once against the signer workflow, the source commit and a GitHub-hosted runner. | Run-block tests, the source of actions/attest v4.2.2, `gh attestation verify --help`. | Measure `egress:` for Sigstore and syft. |
| codeql, scorecard | A step that leaks the `security-events: write` token. | harden-runner in audit mode. | Rule R13. | Measure `egress:`, then switch to block mode. |

## Read-only checks

| Workflow | Threat | Defense |
|---|---|---|
| zizmor, actionlint | A checker that cannot read new syntax fails in every repository. | Only two known gaps are ignored, each with its reason, and the catalog validates against the current SchemaStore schema. |
| secrets | A secret pushed in a pull request. | The gitleaks binary, pinned by SHA-256. The gitleaks action is commercial and calls keygen.sh. |
| container | A malicious Dockerfile in a pull request. | The image is built with a read token and no secret, and never pushed. hadolint is pinned by SHA-256. |
| pr-title, branch-name, changelog, dco | An injected title, branch name or body. | The text goes through `env:` only, and ship-it is pinned by version. |
| dependency-review | Nothing specific: it uses a read token and GitHub's own action. | It runs only once `CODE_SCANNING` is set. |
| links, license-headers, actions-lock | Nothing specific. | Read token only. |

## Attacks this model answers

- Tags rewritten to malicious commits, as in tj-actions/changed-files (2025) and trivy-action (2026). The lockfile pins actions, and a full SHA pins the catalog.
- Cache poisoning of release pipelines. Workflows that sign or publish run with `cache-mode: none` (rule R7).
- Pwn requests, where `pull_request_target` checks out untrusted code. Workflows use `pull_request` (rule R6), and `actionshelf policy` can block the event for the whole repository.
- Prompt injection of AI agents in CI, such as CVE-2025-66032 in claude-code-action. Rule R11 covers it, and no catalog entry runs an agent.
- A package taken over and published through a dependency update. The seven-day cooldown and `maintainer-changes` answer it.

The decisions behind these defenses are in [ADR 0010](../adr/0010-pinning.md) and [ADR 0011](../adr/0011-hardening-late-2026.md).
