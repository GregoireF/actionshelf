# Resolve a sync conflict

```console
$ actionshelf sync
conflict .github/workflows/actionshelf.yml  (edited by hand since the last sync; `--force` overwrites)

1 conflict(s): nothing written
```

`sync` writes nothing while a conflict remains. Look at what changed:

```console
$ actionshelf sync --dry-run --diff
```

Then choose what to do with the hand edit.

| The hand edit | What to do |
|---|---|
| Sets something an input covers | Move it into the manifest as an input, then run `actionshelf sync --force`. |
| Is something every repository should get | Change the catalog entry, release the catalog, then run `sync --force`. |
| Is specific to this repository and no input covers it | Keep a hand-written workflow under another name, remove the entry from the manifest, then run `sync`. |
| Was a mistake | Run `actionshelf sync --force`. |

A conflict can also come from a hand-written file that has the name of a generated one (`hand-written file` in the message). `actionshelf adopt` handles that case. It replaces the file only when the catalog does everything the file did.

## "several catalog refs"

```console
error: generated workflows use several catalog refs (v0.1.0, v0.2.0); merge the pending Dependabot pull requests or set `catalog:` by hand
```

Either a Dependabot pull request was only partly merged, or one caller was changed by hand. Merge the pending Dependabot pull request, or set `catalog:` in the manifest to the version you want and run `sync --force`.
