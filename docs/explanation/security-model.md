# Security model

actionshelf checks the supply chain of other repositories, so its own choices follow the same rules. Each choice below answers a known attack.

| Threat | Choice | Where it is enforced |
|---|---|---|
| A tag is moved to malicious code, as happened to tj-actions/changed-files and trivy-action. | Actions are pinned by exact tag in the YAML and by SHA in `actions.lock`, and `gh actions-lock --verify` runs on every pull request. The catalog itself is pinned by full SHA in every caller, because the lockfile does not pin calls to reusable workflows. | [ADR 0010](../adr/0010-pinning.md), the `actions-lock` entry, rules R1 and R2 |
| A hijacked release is adopted the day it ships. | Dependabot waits 7 days before proposing a version, and the same delay applies to pins changed by hand. | The `solo-safe` profile, rule R10 |
| A pull request from a fork runs with write access. | Workflows use `pull_request`. `pull_request_target`, which GitHub blocks by default in public repositories since 2026-12-02, is reported. | Rule R6, the `dependabot-automerge` entry |
| A job gets more rights than it needs. | `permissions: {}` at the top of every workflow. Each caller job grants only what its entry lists, and the called workflow can never get more. | `catalog.yml`, rule R4, `catalog-check` |
| The checkout token leaks through an artifact. | `persist-credentials: false` on every checkout. | Rule R5 |
| A poisoned cache reaches a release. | Workflows that sign or publish run with `cache-mode: none`. | Rule R7 |
| A compromised step sends a token out. | harden-runner is the first step of every job that holds a write or OIDC token, in block mode where the endpoints are known. | Rule R13, the catalog workflows |
| Untrusted text, such as a pull request title, body or branch name, runs as a script. | It reaches scripts through `env:`, never through `${{ }}` inside `run:`. | Every catalog workflow, checked by zizmor |
| An AI agent is steered by text anyone can write. | An agent started by such text holds no write or OIDC token. | Rule R11 |
| A downloaded tool is swapped. | Its SHA-256 is pinned and checked with `sha256sum --check --strict`. | The `secrets`, `container` and `license-headers` entries |
| A secret is committed by mistake. | gitleaks scans the commits of each pull request and push. | The `secrets` entry |
| A runner image changes under you. | Explicit labels such as `ubuntu-26.04` or `ubuntu-slim`, never `*-latest`. | Rule R12 |
| A stuck job burns minutes. | `timeout-minutes` on every job, and a concurrency group per workflow. | Rules R8 and R9 |

## Tokens

actionshelf itself holds no token. Generated callers use each repository's `GITHUB_TOKEN`, with the permissions of their entry. Writing files under `.github/workflows/` from CI would need the `workflows` permission, which `GITHUB_TOKEN` cannot get. That is why `sync` runs on your machine and CI only checks with `sync --check`. If an unattended sync is ever added, it will use short-lived tokens bound to one repository, such as Octo STS, and never a stored personal token.

## Secrets a repository needs

The catalog's entries use no secret, only each repository's `GITHUB_TOKEN`. A repository that needs one, such as a signing key or a cloud token, can keep it in Doppler and read it through GitHub OIDC, so that no secret is stored in GitHub at all:

```yaml
jobs:
  sign:
    environment: ci             # the Doppler identity trusts this environment only
    permissions:
      contents: read
      id-token: write           # the job's OIDC token, exchanged for a short-lived Doppler token
    steps:
      - uses: DopplerHQ/secrets-fetch-action@v2.0.1
        with:
          auth-method: oidc
          doppler-identity-id: ${{ vars.DOPPLER_IDENTITY_ID }}
          doppler-project: my-repo
          doppler-config: ci
```

The Doppler identity of each repository trusts one subject, `repo:<owner>/<repo>:environment:<env>`, and its ID is stored in the `DOPPLER_IDENTITY_ID` variable. Another repository, a fork, a pull request or a job outside the environment gets nothing.

## What is not covered yet

Some claims wait for a measurement on the sandbox. The block-mode endpoint lists of scorecard, codeql and the Go-based entries are not measured yet, so these entries run harden-runner in audit mode. It is also not yet measured whether a skipped job may ask for a permission its caller does not grant, which matters for the SARIF upload of zizmor.
