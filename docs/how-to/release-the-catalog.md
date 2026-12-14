# Release the catalog

A catalog release reaches every repository as a Dependabot pull request that merges itself, so it is tested before it is tagged.

1. In the catalog checkout, run `gh actions-lock` and review the diff of `.github/workflows/actions.lock`. The actions used inside the catalog's workflows are pinned by this lockfile, not by the callers' lockfiles. A repository that requires a lockfile blocks calls to a reusable workflow from a repository that has none.
2. Run `actionshelf catalog-check .` and `actionshelf doctor`. Both must be clean.
3. Try the change on the repositories that use the catalog with `bench/fleet.py --catalog-dir`.
4. Run `sync --catalog-sha <candidate commit>` in GregoireF/sandbox, open a pull request there, and check that every job and the gate pass.
5. Add one changelog fragment per change in `changelog.d/`.
6. Tag `vX.Y.Z` as an immutable release, so the tag cannot be moved or deleted.
7. Watch the Dependabot pull requests arrive in the repositories during their weekly slot, once the seven-day cooldown has passed.

## Choose the version

| Change | Version |
|---|---|
| A fix or a pin bump | Patch |
| A new entry, or a new input with a default | Minor |
| An input removed or renamed, a permission added to an entry, a trigger changed | Major |

A major release also merges by itself in the repositories, which is why step 4 cannot be skipped.
