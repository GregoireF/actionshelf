# Rules checked by `doctor`

Each rule links to the document it is based on. `doctor --fix` fixes the rules marked "yes" in the Fix column.

| Rule | What it checks | Fix | Source |
|---|---|---|---|
| R1 | `.github/workflows/actions.lock` exists when the repository has workflows. | No. Run `gh actions-lock`. | [Workflow dependency lockfiles](https://docs.github.com/en/actions/concepts/security/workflow-dependency-lockfiles) |
| R2 | A reusable workflow from another repository (`jobs.<id>.uses`) is called by its full commit SHA, because the lockfile does not pin these calls. | No, the SHA has to be looked up. `sync` writes it for catalog callers. | [Workflow dependency lockfiles](https://docs.github.com/en/actions/concepts/security/workflow-dependency-lockfiles) |
| R3 | A reference to the same repository uses `$/` rather than `./`. | No, because actionlint 1.7.12 rejects `$/`. | [Changelog, 2026-07-30](https://github.blog/changelog/2026-07-30-reference-same-repository-actions-with-self-repository-syntax/) |
| R4 | Every workflow with jobs sets `permissions:` at the top. | No | [OWASP GitHub Actions cheat sheet](https://cheatsheetseries.owasp.org/cheatsheets/GitHub_Actions_Security_Cheat_Sheet.html) |
| R5 | Every `actions/checkout` step sets `persist-credentials: false`. | Yes, except in jobs that push with git. | [zizmor: artipacked](https://docs.zizmor.sh/audits/#artipacked) |
| R6 | No workflow uses `pull_request_target`, which GitHub blocks by default in public repositories since 2026-12-02. | No | [Securely using pull_request_target](https://docs.github.com/en/actions/reference/security/securely-using-pull_request_target) |
| R7 | A workflow with a job that signs or publishes (`id-token`, `attestations` or `packages` set to `write`) sets `cache-mode: none`. | Yes, at the top of the workflow. | [Changelog, 2026-09-10](https://github.blog/changelog/2026-09-10-control-github-actions-cache-access-with-cache-mode) |
| R8 | Every job that runs steps sets `timeout-minutes`. | Yes, with `--timeout` minutes (30 by default). | [OWASP GitHub Actions cheat sheet](https://cheatsheetseries.owasp.org/cheatsheets/GitHub_Actions_Security_Cheat_Sheet.html) |
| R9 | The workflow or one of its jobs has a `concurrency:` group. | Yes, one group per workflow and ref. Only pull request runs are cancelled, and a push or a release waits its turn. | [OWASP GitHub Actions cheat sheet](https://cheatsheetseries.owasp.org/cheatsheets/GitHub_Actions_Security_Cheat_Sheet.html) |
| R10 | `.github/dependabot.yml` exists, covers `github-actions`, and sets a cooldown of at least 7 days for each ecosystem. | No. `sync` writes the file. | [zizmor: dependabot-cooldown](https://docs.zizmor.sh/audits/#dependabot-cooldown) |
| R11 | An AI agent action (claude-code-action, run-gemini-cli, codex-action) started by content anyone can write (`issues`, `issue_comment`, `pull_request_target`, reviews, discussions) holds no write or OIDC token and does not set `allowed_non_write_users: "*"`. | No. Split the job that reads from the job that acts. | [GHSA-xq4m-mc3c-vvg3](https://github.com/anthropics/claude-code-action/security/advisories/GHSA-xq4m-mc3c-vvg3) |
| R12 | Jobs use explicit runner labels, because a `*-latest` label changes OS without a commit. Retired labels are reported with their retirement date. | Yes. `ubuntu-latest` becomes `ubuntu-26.04`, `macos-latest` becomes `macos-26`, and `windows-latest` becomes `windows-2025`, the images these labels pointed to on 2026-11-29. | [actions/runner-images#14254](https://github.com/actions/runner-images/issues/14254) |
| R13 | A job that holds a write or OIDC token starts with `step-security/harden-runner`. | No. Choose between audit and block mode yourself. | [GHSA-mrrh-fwg8-r2c3](https://github.com/advisories/GHSA-mrrh-fwg8-r2c3) |

A workflow triggered only by `workflow_call` needs no `concurrency` group, because its caller has one. A job that calls a reusable workflow is not checked by R13, since the called workflow's own jobs are.

## Silence one finding

Write the rule and a reason in a comment on the line of the finding:

```yaml
    uses: ./.github/workflows/zizmor.yml # actionshelf: ignore[R3] actionlint 1.7.12 rejects $/
```

A comment without a reason silences nothing. To silence several rules on one line, write `ignore[R3,R5]`.

## Output

```text
.github/workflows/ci.yml:24: R12 job `test`: `ubuntu-latest` changes OS without a commit; use an explicit label
```

`--format json` prints a list of objects with the keys `rule`, `file`, `line`, `message` and `source`. `--format github` prints one workflow command per finding, such as `::warning file=.github/workflows/ci.yml,line=24,title=actionshelf R12::...`, which GitHub shows as an annotation on the pull request.

## Relation to zizmor

zizmor audits one repository in depth, for template injection, dangerous triggers or excessive permissions, and the `zizmor` entry runs it on every pull request. `doctor` covers the hygiene a catalog can enforce across many repositories and fix line by line. The two are meant to run together.
