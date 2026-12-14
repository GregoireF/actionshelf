# Catalog entries

This page is generated from `catalog.yml` by `scripts/catalog_reference.py`. Do not edit it by hand.

A grouped entry runs as a job of `.github/workflows/actionshelf.yml`, behind the `gate`
check. Every other entry gets its own caller. A brick is called from your own workflows.
The runner and the pinned tools come from each reusable workflow.

| Entry | Layout | What it does | Triggers | Permissions | Inputs |
|---|---|---|---|---|---|
| `zizmor` | grouped | Security audit (zizmor) and syntax check (actionlint) of the workflows. | pull_request, push (branches: main) | contents: read<br>actions: read | none |
| `actions-lock` | grouped | Fail when .github/workflows/actions.lock does not match the workflows (`gh actions-lock --verify`). | pull_request, push (branches: main) | contents: read | `ignore-local-actions` (boolean, default false) |
| `codeql` | grouped | CodeQL with the security-extended queries on the detected languages and on the workflows.<br>runs when `vars.CODE_SCANNING == 'true'` | pull_request, push (branches: main), schedule (weekly) | contents: read<br>actions: read<br>security-events: write | `languages` (string, default "auto") |
| `dependency-review` | grouped | Fail a pull request that adds a dependency with a known vulnerability.<br>runs when `vars.CODE_SCANNING == 'true'` | pull_request | contents: read | `fail-on-severity` (string, default "moderate") |
| `secrets` | grouped | Secrets committed by mistake, found by gitleaks (open source binary, pinned SHA-256) in the commits of a pull request or a push. | pull_request, push (branches: main) | contents: read | none |
| `pr-title` | grouped | Pull request title follows gitmoji + Conventional Commits, checked by ship-it's parser. | pull_request (types: opened edited synchronize reopened) | contents: read | none |
| `branch-name` | grouped | Branch name follows ship-it's conventions (`ship check branch`). | pull_request (types: opened synchronize reopened) | contents: read | none |
| `dco` | grouped | Every commit of a pull request carries a DCO sign-off, checked by ship-it. | pull_request (types: opened synchronize reopened) | contents: read | none |
| `changelog` | grouped | A feat, fix, perf or security pull request adds a changelog.d/ fragment (ship-it's norm and checker). | pull_request (types: opened edited synchronize reopened labeled unlabeled) | contents: read | none |
| `license-headers` | grouped | Every source file carries its SPDX license header (GregoireF/addlicense). | pull_request, push (branches: main) | contents: read | `args` (string, default "--check .") |
| `reuse` | grouped | Every file has a known copyright and license, in its header or in REUSE.toml (`reuse lint`). | pull_request, push (branches: main) | contents: read | none |
| `container` | grouped | Lint the Dockerfile (hadolint, pinned SHA-256) and build the image without pushing it. | pull_request, push (branches: main) | contents: read | `dockerfile` (string, default "Dockerfile")<br>`context` (string, default ".") |
| `authorship` | grouped | The pull request says how it was written, one box of the template's Authorship section, as ship-it's norm asks. | pull_request (types: opened edited synchronize reopened) | contents: read | none |
| `pr-labels` | grouped | Type and size labels on each pull request (`ship label`). | pull_request (types: opened synchronize reopened) | contents: read<br>pull-requests: write | none |
| `dependabot-automerge` | grouped | Auto-merge Dependabot pull requests of the allowed update types once required checks pass. Uses `pull_request`, never `pull_request_target`. | pull_request | contents: write<br>pull-requests: write | `update-types` (string, default "patch,minor")<br>`always-merge` (string) |
| `links` | own file | Broken links in Markdown files (lychee). | pull_request (paths: **.md), schedule (weekly), workflow_dispatch | contents: read | `paths` (string, default "**/*.md") |
| `scorecard` | own file | OpenSSF Scorecard to code scanning, without an OIDC token (`scorecard-publish` also publishes the badge).<br>runs when `vars.CODE_SCANNING == 'true'` | push (branches: main), schedule (weekly), workflow_dispatch | contents: read<br>issues: read<br>pull-requests: read<br>checks: read<br>security-events: write | none |
| `scorecard-publish` | own file | OpenSSF Scorecard to code scanning and to the public Scorecard API (README badge); holds an OIDC token.<br>runs when `vars.CODE_SCANNING == 'true'` | push (branches: main), schedule (weekly), workflow_dispatch | contents: read<br>issues: read<br>pull-requests: read<br>checks: read<br>security-events: write<br>id-token: write | none |
| `labels` | own file | Repository labels from ship-it's taxonomy and .github/ship.json (`ship sync`); ship-it is the only source of labels. | push (branches: main, paths: .github/ship.json), schedule (monthly), workflow_dispatch | contents: read<br>issues: write | none |
| `stale` | own file | Mark idle issues and pull requests, close idle issues, lock old closed threads. | schedule (daily), workflow_dispatch | issues: write<br>pull-requests: write | `days-before-stale` (number, default 90)<br>`days-before-issue-close` (number, default 30) |
| `keepalive` | own file | Re-enable the workflows GitHub disabled after 60 days without repository activity. | schedule (monthly), workflow_dispatch | actions: write | none |
| `deployments-prune` | own file | Keep the newest deployments of each environment and the live one, delete the others, report environments with none. | schedule (weekly), workflow_dispatch | deployments: write | `keep` (number, default 1)<br>`dry-run` (boolean, default false) |
| `heal` | own file | Re-run a failed workflow of main or of a schedule once, then open an issue if it fails again; close it when green. | workflow_run (workflows: auto, types: completed) | actions: write<br>issues: write | none |
| `release-provenance` | brick | SLSA provenance and an attested SPDX SBOM for the artifacts of a release job, verified on the spot (signer workflow, source commit). | called by your workflow | contents: read<br>actions: read<br>id-token: write<br>attestations: write | `artifact` (string)<br>`subject-path` (string)<br>`sbom` (boolean, default true)<br>`signer-workflow` (string, default "GregoireF/actionshelf-catalog/.github/workflows/release-provenance.yml") |

## Runners and pinned tools

| Entry | Runner | Pinned actions and tools | Egress |
|---|---|---|---|
| `zizmor` | ubuntu-26.04 | `actions/checkout@v7.0.1`<br>`actions/setup-go@v7.1.0`<br>`zizmorcore/zizmor-action@v0.9.2`<br>`actionlint 1.7.12`<br>`zizmor 1.33.1` | audit (not measured yet) |
| `actions-lock` | ubuntu-slim | `actions/checkout@v7.0.1`<br>`gh-actions-lock 0.5.1` | audit (not measured yet) |
| `codeql` | ubuntu-26.04 | `actions/checkout@v7.0.1`<br>`github/codeql-action/analyze@v4.39.5`<br>`github/codeql-action/init@v4.39.5`<br>`step-security/harden-runner@v2.24.0` | audit (not measured yet) |
| `dependency-review` | ubuntu-slim | `actions/checkout@v7.0.1`<br>`actions/dependency-review-action@v5.0.1` | audit (not measured yet) |
| `secrets` | ubuntu-slim | `actions/checkout@v7.0.1`<br>`gitleaks 8.30.1` | audit (not measured yet) |
| `pr-title` | ubuntu-slim | `GregoireF/ship-it/actions/check-title@v0.2.0`<br>`ship 0.2.0` | audit (not measured yet) |
| `branch-name` | ubuntu-slim | `actions/setup-go@v7.1.0`<br>`ship 0.2.0` | audit (not measured yet) |
| `dco` | ubuntu-slim | `actions/checkout@v7.0.1`<br>`actions/setup-go@v7.1.0`<br>`ship 0.2.0` | audit (not measured yet) |
| `changelog` | ubuntu-slim | `actions/checkout@v7.0.1`<br>`actions/setup-go@v7.1.0`<br>`ship 0.2.0` | audit (not measured yet) |
| `license-headers` | ubuntu-slim | `actions/checkout@v7.0.1`<br>`addlicense 1.0.1` | audit (not measured yet) |
| `reuse` | ubuntu-slim | `actions/checkout@v7.0.1`<br>`astral-sh/setup-uv@v10.4.2`<br>`reuse 6.3.0` | audit (not measured yet) |
| `container` | ubuntu-26.04 | `actions/checkout@v7.0.1`<br>`docker/build-push-action@v7.4.0`<br>`docker/setup-buildx-action@v4.4.1`<br>`hadolint 2.15.1` | audit (not measured yet) |
| `authorship` | ubuntu-slim | `actions/setup-go@v7.1.0`<br>`ship 0.2.0` | audit (not measured yet) |
| `pr-labels` | ubuntu-slim | `actions/checkout@v7.0.1`<br>`actions/setup-go@v7.1.0`<br>`step-security/harden-runner@v2.24.0`<br>`ship 0.2.0` | `api.github.com:443` |
| `dependabot-automerge` | ubuntu-slim | `dependabot/fetch-metadata@v3.1.0`<br>`step-security/harden-runner@v2.24.0` | `api.github.com:443`<br>`github.com:443` |
| `links` | ubuntu-slim | `actions/checkout@v7.0.1`<br>`lycheeverse/lychee-action@v2.9.0` | audit (not measured yet) |
| `scorecard` | ubuntu-26.04 | `actions/checkout@v7.0.1`<br>`github/codeql-action/upload-sarif@v4.39.5`<br>`ossf/scorecard-action@v2.6.0`<br>`step-security/harden-runner@v2.24.0` | audit (not measured yet) |
| `scorecard-publish` | ubuntu-26.04 | `actions/checkout@v7.0.1`<br>`github/codeql-action/upload-sarif@v4.39.5`<br>`ossf/scorecard-action@v2.6.0`<br>`step-security/harden-runner@v2.24.0` | audit (not measured yet) |
| `labels` | ubuntu-slim | `actions/checkout@v7.0.1`<br>`actions/setup-go@v7.1.0`<br>`step-security/harden-runner@v2.24.0`<br>`ship 0.2.0` | audit (not measured yet) |
| `stale` | ubuntu-slim | `actions/stale@v11.0.0`<br>`dessant/lock-threads@v6.0.2`<br>`step-security/harden-runner@v2.24.0` | `api.github.com:443` |
| `keepalive` | ubuntu-slim | `step-security/harden-runner@v2.24.0` | `api.github.com:443` |
| `deployments-prune` | ubuntu-slim | `step-security/harden-runner@v2.24.0` | `api.github.com:443` |
| `heal` | ubuntu-slim | `step-security/harden-runner@v2.24.0` | `api.github.com:443` |
| `release-provenance` | ubuntu-slim | `actions/attest@v4.2.2`<br>`actions/download-artifact@v8.0.2`<br>`anchore/sbom-action@v0.24.4`<br>`step-security/harden-runner@v2.24.0` | audit (not measured yet) |
