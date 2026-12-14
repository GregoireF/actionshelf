# Add or remove a workflow

## Add an entry

```console
$ actionshelf add links stale
links: added
stale: added
$ actionshelf sync
```

The [catalog reference](../reference/catalog-entries.md) lists the entries and what each one does. `add` keeps the style of your list. A list written one item per line gets a new line, and a list written on one line (`workflows: [zizmor, secrets]`) stays on one line.

## Pass inputs

Replace the entry name with a mapping of its inputs:

```yaml
workflows:
  - dependency-review: {fail-on-severity: high}
  - stale: {days-before-issue-close: -1}
  - license-headers: {args: --check --ignore "*.md" .}
```

`sync` rejects an input the entry does not have, or a value of the wrong type, and lists the inputs the entry accepts.

## Remove an entry

```console
$ actionshelf remove stale
stale: removed
$ actionshelf sync
delete   .github/workflows/stale.yml  (no longer generated)
```

A pull request entry is removed from `.github/workflows/actionshelf.yml` and from the list of jobs `gate` waits for. `sync` never deletes a generated file that was edited by hand. It reports a conflict instead.

## Check before you commit

```console
$ actionshelf sync --dry-run --diff
```
