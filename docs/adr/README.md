# Architecture decision records

Each record states a decision and the evidence behind it: a benchmark you can run again, a test, or a cited source. A decision is never rewritten. A new record replaces it, and corrections are dated in the record they correct.

| Record | Decision |
|---|---|
| [0001](0001-repositories.md) | Separate repositories for the CLI, the catalog and the Marketplace action. |
| [0002](0002-yaml-editing.md) | Locate nodes with ruamel.yaml and patch the text, which kept 496 real files intact. |
| [0003](0003-toolchain.md) | uv, ruff, pytest and ty, with two runtime dependencies. |
| [0004](0004-license.md) | Apache-2.0 for the CLI, the catalog and the action. |
| [0005](0005-sync-ownership.md) | Generated files carry a hash, and `sync` never overwrites a hand edit and follows Dependabot. |
| [0006](0006-adopt.md) | `adopt` takes over what the catalog fully covers, and never loses a feature. |
| [0007](0007-grouped-workflow-and-gate.md) | One grouped pull request workflow behind a `gate` check. |
| [0008](0008-composite-action-not-docker.md) | A composite action rather than a Docker action, measured faster both cold and warm. |
| [0009](0009-documentation.md) | Diátaxis, Mermaid, and Zensical with mkdocstrings. |
| [0010](0010-pinning.md) | Exact tags with a lockfile, a seven-day cooldown, binaries checked by SHA-256, and the catalog pinned by SHA. |
| [0011](0011-hardening-late-2026.md) | Hardening against the 2026 CI attacks: cache-mode, rules R7 and R11, the event policy, egress lists, and safer automerge, pr-labels and heal. |
| [0012](0012-rule-numbering-and-r13.md) | Rules numbered R1 to R13 without gaps, rule R13 for harden-runner, and the Dependabot time zone option. |
