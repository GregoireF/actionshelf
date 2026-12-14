# 0011: Hardening against the 2026 CI attacks, and preparing for GitHub's roadmap

Status: accepted on 2026-11-29. Rule numbers follow [0012](0012-rule-numbering-and-r13.md).

Every new syntax below was checked in a primary source, either the official schema or GitHub's own code, then run through actionlint, zizmor, the current SchemaStore schema and the catalog's tests.

## What changed, and the attack each change answers

| Change | Attack or risk | Proof |
|---|---|---|
| `cache-mode: none` on every catalog workflow and every generated caller. | Cache poisoning, where a cache written by a compromised workflow is restored into another. | The key and its values are in SchemaStore's `github-workflow.json` (added on 2026-09-11, #6340) at workflow, job and reusable-job level. `@actions/cache` honors `ACTIONS_CACHE_MODE` (actions/toolkit, `packages/cache/src/internal/config.ts`). 32 workflows validate against the schema. |
| Rule R7: a workflow that signs or publishes sets `cache-mode: none` for every job, and `doctor --fix` adds it. | A build job restores a poisoned cache and hands its artifact to the job that signs it. | Tests on a release shaped as build then publish. The rule found 3 jobs in actionshelf's own release and pages workflows, now fixed. |
| Rule R11: an AI agent action started by `issues`, `issue_comment`, `pull_request_target` or similar events holds no write or OIDC token, and does not set `allowed_non_write_users: "*"`. | Prompt injection that turns an agent into a credential thief, as in CVE-2025-66032 (GHSA-xq4m-mc3c-vvg3, claude-code-action), "Comment and Control" (2026-04) and "Clinejection" (2026-02). | Tests on the vulnerable triage workflow described in the advisory. |
| `actionshelf policy`, which prints the smallest `restrict_action_events` policy for the repository. | Events nobody uses, such as `pull_request_target`, `repository_dispatch` or `issue_comment`, stay available to an attacker. | Workflow execution protections became generally available on 2026-09-17. No showcase repository needs `pull_request_target`. |
| An `egress:` list per catalog entry, which `catalog-check` holds harden-runner's block mode to. | A compromised step that sends secrets out. | The same list can become the policy of GitHub's native egress firewall once it ships, announced for a public preview 6 to 9 months after 2026-03-26. |
| dependabot-automerge gets a `disarm` job, refuses `maintainer-changes`, matches always-merge names exactly and requires Dependabot as the sender. | Extra commits pushed to a Dependabot pull request with auto-merge on, a package takeover, or a lookalike repository name. | The `action.yml` of fetch-metadata v3.1.0 lists `maintainer-changes`. Run-block tests in the catalog. |
| pr-labels is split into `compute`, with a read token and the base branch's settings, and `apply`, with the write token, no checkout and validated label names. | Untrusted pull request content processed by the job that holds a write token. | `ship label` v0.1.2 computes the labels from the API and prints `{added, removed}`. Run-block tests found a silent pass on invalid names, now fixed. |
| heal retries only `push`, `schedule` and `workflow_dispatch` runs of the same repository. | An automatic retry of a run started by someone else's input. | Run-block tests of retry, report and close. |
| scorecard is split into `scorecard`, with no OIDC token, and `scorecard-publish`. `adopt` maps a publishing scorecard workflow to the latter and reports an option it drops. | An OIDC token in a job that does not publish. | The "Workflow Restrictions" section of the scorecard-action v2.6.0 README. |
| release-provenance attests an SPDX SBOM with the provenance, and verifies both at once with `--signer-workflow`, `--source-digest` and `--deny-self-hosted-runners`. | A signed artifact that nobody checks before it ships. | actions/attest v4.2.2 (`sbom-path`, predicate type taken from `spdxVersion`), `gh attestation verify --help`, run-block tests. |

## Tools that lag behind GitHub

| Tool | What it does not know yet | What the catalog does |
|---|---|---|
| actionlint 1.7.12, the latest release (2026-03-30) | `ubuntu-26.04`, `cache-mode` and the `$/` references of rule R3, which it reports as calls with no ref. | The `zizmor` entry ignores exactly these messages. |
| The VS Code GitHub Actions extension (actions/languageservices) | `cache-mode`, reported as an unexpected value (actions/languageservices#397, github/vscode-github-actions#627). | Nothing: the warning is wrong, and this record says why. Each workflow carries a one-line comment that points here. |
| zizmor 1.32.0 | It finds the lockfile only from the root of a git checkout. | CI always runs in a checkout. |

The catalog's CI validates every workflow against the current SchemaStore schema, which added `cache-mode` the day after GitHub shipped it.

## GitHub features announced but not shipped

GitHub's roadmap of 2026-03-26 announces three features the catalog is ready for. Scoped secrets, bound to a workflow, branch or environment with no implicit inheritance, change nothing for the catalog, which uses no secret, and the repositories get theirs from iac, which keeps them encrypted with SOPS. The native egress firewall can take its policy from the `egress:` lists. Hardened publishing of actions adds little, since callers already pin the catalog by SHA and catalog releases are immutable.

## To measure on the sandbox

Three points wait for a measurement: whether repositories owned by a user accept `actions/policies` (the REST documentation says `evaluate` mode is for Enterprise only), the `egress:` lists in block mode, and `gh pr merge --disable-auto` with the permissions of the `disarm` job.
