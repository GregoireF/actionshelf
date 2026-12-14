# Try a catalog change before it is released

Before a catalog change is tagged, try it on real repositories:

```console
$ actionshelf sync --catalog-dir ../actionshelf-catalog --dry-run --diff
$ actionshelf adopt --catalog-dir ../actionshelf-catalog --dry-run
```

`--catalog-dir` reads `catalog.yml` from your checkout and checks that every entry has its reusable workflow. The generated callers still point at the catalog version named in the manifest. Only the index comes from your disk.

To see the effect of a change on several repositories at once, without touching them:

```console
$ uv run python bench/fleet.py --catalog-dir ../actionshelf-catalog ../kiwa ../ship-it ../telly
```

The script clones each repository into a temporary directory, runs `init`, `sync` twice and `doctor --fix`, and prints the findings before and after.
