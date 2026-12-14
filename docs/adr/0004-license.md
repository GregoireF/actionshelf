# 0004: Licenses

Status: accepted on 2026-11-29, revised on 2026-12-13 to follow the fleet baseline.

## Decision

The CLI, the catalog and the action are under Apache-2.0.

| Repository | License |
|---|---|
| `actionshelf` | Apache-2.0 |
| `actionshelf-action` | Apache-2.0 |
| `actionshelf-catalog` | Apache-2.0 |

The documentation (`docs/`, the README, CHANGELOG, CONTRIBUTING and SECURITY files, `changelog.d/`) is under CC-BY-4.0, so that a page can be quoted or adapted with a credit and nothing more.

Source files carry an SPDX header line. Files that cannot carry one (Markdown, JSON, test fixtures) are covered by `REUSE.toml`, the license texts are in `LICENSES/`, and the `reuse` catalog entry runs `reuse lint` on every pull request. `LICENSE` stays at the root, where GitHub and package indexes look for it.

## Why Apache-2.0

Companies run these tools in CI on their security configuration, so the explicit patent grant of section 3 and the contribution terms of section 5 matter. Comparable infrastructure tools use the same license, such as astral-sh/uv and ossf/scorecard, and so do the maintainer's other tools. The fleet baseline (iac ADR 0016) makes Apache-2.0 the default for every repository of the account.

## What changed on 2026-12-13

The first version put the catalog and the sandbox under MIT, because GitHub's starter workflows and most actions use it and a catalog workflow can be copied by hand. Two facts changed that. The catalog is called by reference and never copied: `sync` writes thin callers, and those callers belong to the repository that holds them, whatever the catalog's license. The sandbox is no longer an actionshelf repository: its tests moved to the shared GregoireF/sandbox, which has its own license. Keeping one license for the 3 repositories also removes an exception to the fleet baseline.
