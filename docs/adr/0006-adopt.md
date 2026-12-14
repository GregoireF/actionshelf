# 0006: adopt takes over what the catalog fully covers, and never loses a feature

Status: accepted on 2026-11-29. Rule numbers follow [0012](0012-rule-numbering-and-r13.md).

## Decision

`actionshelf adopt` matches hand-written workflows to catalog entries by what they do, never by file name.

A job belongs to an entry when the entry's signature explains its steps, apart from neutral steps such as checkout, harden-runner or setup-go. For example, `dependabot/fetch-metadata` followed by `gh pr merge --auto` is `dependabot-automerge`. A single step the signature does not explain means the job does more than the entry.

A job that asks for more permissions than the entry grants is not covered, because the catalog version could not do the same thing. kiwa's `zizmor-sarif` job, which needs `security-events: write`, is one example.

Settings are carried over. When the entry exposes a value of the old step as an input and the value differs from the default, `adopt` writes it into the manifest. kiwa, for instance, passes a license template and an ignore list to addlicense. Expressions (`${{ }}`) are not carried.

Each file gets one of two outcomes. When every job is covered, the file is replaced if a generated file has its path, or deleted if another generated file, such as the grouped `actionshelf.yml`, covers it. When some jobs do more, the file is partial. It stays as it is and is listed, and its entries are left out of the manifest so that the work never runs twice.

A hand-written `dependabot.yml` is replaced when the `solo-safe` profile reproduces it. Its `labels`, `open-pull-requests-limit` and `ignore` settings are carried into the manifest, and ignore rules keep their ecosystem. Anything else, such as registries, labels that differ between ecosystems or `allow` rules, keeps the file, and the manifest gets `dependabot.profile: manual`.

Replacing and deleting happen in the same change, with no shadow mode. Reverting that change is the rollback.

## Evidence

`init`, then `adopt`, then `doctor --fix` ran on throwaway clones of the 6 showcase repositories on 2026-11-29, with a catalog of 22 entries.

| Repository | Findings before and after | Kept by hand, and why | Carried over |
|---|---|---|---|
| kiwa | 38 to 6 | `zizmor.yml`, for its SARIF job. | The addlicense template and ignore list. |
| ship-it | 36 to 5 | `pr-title.yml` for its authorship job, `zizmor.yml` for SARIF. | The Dependabot `ignore` rules. |
| addlicense | 40 to 7 | `scorecard.yml`, for its extra steps. | Dependabot labels, limit and ignore rules. Its `pull_request_target` auto-merge workflow is deleted. |
| telly | 19 to 7 | `zizmor.yml`, for SARIF. | |
| homebrew-tap | 6 to 5 | `ci.yml`, which also builds and tests. | Dependabot labels. |
| iac | 41 to 8 | `scorecard.yml`, for its extra steps. | |

The total went from 180 to 38. This run came after rule R2 was added and after workflows triggered only by `workflow_call` stopped needing a concurrency group, which removed three false positives from the starting count. Every run exited 0, with no conflict, and `sync --check` passed afterwards. What was left was one lockfile per repository (R1), the concurrency groups (R9), `windows-latest`, `macos-latest` and the `ubuntu-22.04` of cargo-dist (R12), and the `./` references kept where actionlint rejects `$/` (R3).

A rerun on fresh clones on 2026-11-30, with rules R7 and R11 added, went from 215 to 12 findings, and `sync --check` passed in all 6 repositories. R7 alone found 35 jobs of release or publishing workflows running with the default cache. With `gh actions-lock` run on each clone (with `--ignore-local-actions` for ship-it, whose `pr-title` runs a local action), the earlier run went from 180 to 12, and telly reached 0. Each of the 12 findings left needs a decision rather than a rewrite: kiwa's cargo-dist release still targets `ubuntu-22.04` (4 findings, fixed in the dist configuration), seven `./` references are kept while actionlint rejects `$/` (ship-it, homebrew-tap and iac), and addlicense's wiki-sync job pushes with git and keeps its credentials (1 finding).

`tests/test_adopt.py` checks that real files are classified as expected, that no fixture job is claimed by an entry granting fewer permissions, that Dependabot settings are carried or reported, that kiwa's addlicense arguments are carried, and the whole path end to end: the `pull_request_target` file deleted, the partial file kept and not duplicated, the labels carried and `sync` clean.

## What it tells the catalog

The partial files show what the catalog lacks: SARIF upload for zizmor, which waits for probe P6 on the sandbox, and the authorship check, which waits for a ship-it release. Each addition turns a partial file into a replaced one.
