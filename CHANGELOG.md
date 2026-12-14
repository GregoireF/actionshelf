# Changelog

Each pull request adds its entry as a fragment in `changelog.d/`, and the fragments are folded in here when a version is released.

## Unreleased

### Added

- The commands `detect`, `init`, `add`, `remove`, `sync`, `adopt`, `doctor`, `policy`, `baseline`, `catalog-check`, `check` and `schema`.
- `sync` groups pull request entries behind a single `gate` check, pins the catalog by commit SHA, writes `cache-mode: none`, and follows Dependabot's catalog bumps.
- `adopt` hands existing workflows over to the catalog without losing a feature, and carries their settings and Dependabot configuration into the manifest.
- `doctor` checks rules R1 to R13, each with its source, and `doctor --fix` fixes R5, R7, R8, R9 and R12.
- Rule R13 asks for harden-runner as the first step of every job that holds a write or OIDC token.
- The manifest option `dependabot.timezone` sets the time zone of the weekly Dependabot slot, UTC by default.
- `baseline` checks a repository against the OpenSSF OSPS Baseline 2026.08.28.
- `check` runs `doctor`, the `sync` drift check and, in a catalog checkout, `catalog-check`, and exits 1 if one of them fails.
- `policy` computes the smallest GitHub Actions event policy a repository needs.
- `catalog-check` checks a catalog's inputs, permissions, egress lists and top-level `permissions: {}`.
- `schema/actionshelf.schema.json` is the JSON Schema of the manifest, which every manifest written by `init` points editors to.
