# Tutorial: start a new repository

In this tutorial you give a new repository its whole CI setup in one commit: security checks, pull request conventions, a changelog check, Dependabot and a single required check.

You need uv, git, and a repository with at least one file that shows its stack, such as `go.mod`, `pyproject.toml`, `package.json` or `Cargo.toml`.

## 1. Write the manifest

```console
$ uvx actionshelf init
wrote .github/actionshelf.yml
$ uvx actionshelf detect
{
  "stacks": ["go"],
  "ecosystems": {"gomod": ["/"]}
}
```

The repository has no workflow yet, so `detect` does not list `github-actions`. `init` still proposes the GitHub Actions entries (zizmor, actions-lock, secrets, pr-title, changelog and the others) because they apply to every repository. It adds `codeql` because it found Go. Dependabot will watch `github-actions` too, as soon as there are workflows to update.

## 2. Generate the workflows

```console
$ uvx actionshelf sync
create   .github/dependabot.yml
create   .github/workflows/actionshelf.yml
create   .github/workflows/heal.yml
create   .github/workflows/keepalive.yml
create   .github/workflows/labels.yml
create   .github/workflows/scorecard.yml
create   .github/workflows/stale.yml

next: refresh the lockfile with `gh actions-lock`, then review and commit
```

Open `.github/workflows/actionshelf.yml`. It has one short job per pull request entry, each calling the catalog, and a `gate` job that waits for all of them.

## 3. Add the files the checks expect

Some entries check conventions, so the repository needs the files they read.

| Entry | What to add |
|---|---|
| `changelog` | A `changelog.d/` directory and a `CHANGELOG.md`. |
| `license-headers` | An SPDX header in each source file. `addlicense` can add them. |
| `dco` | A sign-off on every commit, with `git commit -s`. |
| `labels` | Optionally, `.github/ship.json` to extend ship-it's label taxonomy. |

## 4. Lock, commit and push

```console
$ gh actions-lock
$ git add -A && git commit -s -m "👷 ci: adopt actionshelf"
$ git push
```

## 5. Require the gate

Add a branch ruleset on `main` that requires the status check `gate`. [Require the gate](../how-to/require-the-gate.md) shows how.

## What you did

The repository now runs a dozen checks and needs only one of them to pass before a merge. Each later improvement to the catalog reaches it as one Dependabot pull request. To change the list of entries later, see [add or remove a workflow](../how-to/add-or-remove-a-workflow.md).
