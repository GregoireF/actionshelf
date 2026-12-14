# Make `gate` the only required check

The generated workflow `.github/workflows/actionshelf.yml` ends with a `gate` job, which passes when none of the other jobs failed. Require `gate`, and only `gate`.

## With a ruleset

1. In the repository settings, open Rules, then Rulesets, and create a branch ruleset.
2. Target the default branch.
3. Under "Require status checks to pass", add `gate`.
4. Add the other protections you want, such as requiring a pull request, a review from code owners, or a linear history.

If your repositories are managed as code, set the required checks of each repository to `["gate"]` there instead.

## With a merge queue

Turn on the merge queue in the same ruleset. Nothing else changes. The grouped workflow already runs on `merge_group`, the entries that check code run there, and `gate` accepts that the entries reading the pull request itself are skipped. [ADR 0007](../adr/0007-grouped-workflow-and-gate.md) explains this choice.

## Your own checks

A hand-written workflow such as `ci.yml` keeps its own required checks next to `gate`. To end up with a single required check per workflow, finish `ci.yml` with its own `re-actors/alls-green` job and require both gates.
