# Changelog

Each pull request adds its entry as a fragment in `changelog.d/`, and the fragments are folded in here when a version is released.

## [Unreleased]

Entries wait in [changelog.d](changelog.d/) until the next release.

## [0.1.1] - 2026-12-17

A security fix for the generated pull request workflow; run `actionshelf sync` after upgrading.

### Security

- Every job of `.github/workflows/actionshelf.yml` runs on every pull request activity type. A title or body edit started a run where the code checks were skipped, and its `gate` passed, so a pull request could become mergeable without them. Run `actionshelf sync` to rewrite the workflow.

## [0.1.0] - 2026-12-14

First release: one manifest per repository, workflows written from the catalog, and checks backed by published sources. Published on GitHub with build provenance; PyPI comes next.

### Added

- The commands `detect`, `init`, `add`, `remove`, `sync`, `adopt`, `doctor`, `policy`, `baseline`, `catalog-check`, `check` and `schema`.
- `sync` groups pull request entries behind a single `gate` check, pins the catalog by commit SHA, writes `cache-mode: none`, and follows Dependabot's catalog bumps.
- `adopt` hands existing workflows over to the catalog without losing a feature, and carries their settings and Dependabot configuration into the manifest.
- `doctor` checks rules R1 to R13, each with its source, and `doctor --fix` fixes R5, R7, R8, R9 and R12.
- `sync` writes the Dependabot commit prefix of the utils norms: `👷 ci` for actions, `📦️ build` for the other ecosystems.
- Rule R13 asks for harden-runner as the first step of every job that holds a write or OIDC token.
- The manifest option `dependabot.timezone` sets the time zone of the weekly Dependabot slot, UTC by default.
- `baseline` checks a repository against the OpenSSF OSPS Baseline 2026.08.28.
- `check` runs `doctor`, the `sync` drift check and, in a catalog checkout, `catalog-check`, and exits 1 if one of them fails.
- `policy` computes the smallest GitHub Actions event policy a repository needs.
- `catalog-check` checks a catalog's inputs, permissions, egress lists and top-level `permissions: {}`.
- `schema/actionshelf.schema.json` is the JSON Schema of the manifest, which every manifest written by `init` points editors to.

[Unreleased]: https://github.com/GregoireF/actionshelf/compare/v0.1.1...HEAD
[0.1.1]: https://github.com/GregoireF/actionshelf/compare/v0.1.0...v0.1.1
[0.1.0]: https://github.com/GregoireF/actionshelf/releases/tag/v0.1.0
